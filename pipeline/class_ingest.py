"""班级去重、幂等入库、变化快照、可信度治理与 CSV 导出。"""

from __future__ import annotations

import csv
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from collectors.base import sha256_text, utc_now_iso
from pipeline.course_classifier import (
    classify_course,
    date_to_natural_quarter,
    infer_enrollment_season,
    normalize_course_name,
    parse_age_range,
    parse_date_iso,
)
from pipeline.ingest import CONFIDENCE_RANK, to_beijing_time_str

ACTUAL_START_RANK = {
    "confirmed_started": 5,
    "in_progress": 5,
    "completed": 5,
    "cancelled": 4,
    "postponed": 3,
    "planned": 2,
    "unknown": 1,
}


class ClassCandidate(BaseModel):
    """统一独立班级候选数据结构（无法获取的字段必须保持 None，绝不默认填 0）。"""

    brand_id: str
    source_id: str
    source_class_id: str | None = None
    class_code: str | None = None
    campus_id: str | None = None
    campus_name_hint: str | None = None
    course_name: str
    class_name: str
    course_category: str | None = None
    age_min: int | None = None
    age_max: int | None = None
    course_level: str | None = None
    delivery_mode: Literal["offline_class", "online", "one_on_one", "hybrid", "unknown"] = "unknown"
    start_date: str | None = None
    end_date: str | None = None
    enrollment_season: Literal["winter", "spring", "summer", "autumn", "unknown"] | None = None
    weekday: str | None = None
    start_time: str | None = None
    end_time: str | None = None
    total_lessons: int | None = None
    lesson_duration_min: int | None = None
    weekly_frequency: float | None = None
    price_cny: float | None = None
    capacity: int | None = None
    remaining_seats: int | None = None
    enrollment_status: Literal["enrolling", "almost_full", "full", "closed", "delisted", "unknown"] = "unknown"
    actual_start_status: Literal[
        "planned", "confirmed_started", "in_progress", "postponed", "cancelled", "completed", "unknown"
    ] = "planned"
    confidence_level: Literal["A", "B", "C", "D"] = "B"
    verification_status: Literal["verified", "unverified", "needs_review"] = "unverified"
    source_url: str = ""
    evidence_summary: str = ""
    raw_payload: dict[str, Any] = Field(default_factory=dict)


def build_composite_identity_key(
    brand_id: str,
    campus_id: str | None,
    normalized_course: str,
    start_date: str | None,
    weekday: str | None,
    start_time: str | None,
    course_level: str | None,
) -> str | None:
    """
    遵循需求 9.3：无独立班号时，仅在关键字段（校区+课程+开课日+上课时段）齐全时生成稳定标识；
    若关键字段缺失，返回 None，绝不强行合并为同一班级。
    """
    if not (brand_id and campus_id and normalized_course and start_date and weekday and start_time):
        return None
    raw_key = f"{brand_id}|{campus_id}|{normalized_course}|{start_date}|{weekday.strip()}|{start_time.strip()}|{(course_level or '').strip().lower()}"
    return f"ck_{sha256_text(raw_key)[:16]}"


def _resolve_campus_id(conn: sqlite3.Connection, cand: ClassCandidate) -> str | None:
    if cand.campus_id:
        row = conn.execute("SELECT campus_id FROM campuses WHERE campus_id = ?", (cand.campus_id,)).fetchone()
        if row:
            return row["campus_id"]
    if cand.campus_name_hint:
        hint = cand.campus_name_hint.strip()
        row = conn.execute(
            """
            SELECT campus_id FROM campuses
            WHERE brand_id = ? AND (canonical_name = ? OR canonical_name LIKE ?)
            LIMIT 1
            """,
            (cand.brand_id, hint, f"%{hint}%"),
        ).fetchone()
        if row:
            return row["campus_id"]
    return None


def _ensure_course(
    conn: sqlite3.Connection,
    brand_id: str,
    course_name: str,
    course_category: str,
    is_target: bool,
    age_min: int | None,
    age_max: int | None,
    course_level: str | None,
    delivery_mode: str,
    now_utc: str,
) -> str:
    norm_name = normalize_course_name(course_name)
    row = conn.execute(
        "SELECT course_id FROM courses WHERE brand_id = ? AND normalized_name = ? AND delivery_mode = ?",
        (brand_id, norm_name, delivery_mode),
    ).fetchone()
    if row:
        conn.execute(
            """
            UPDATE courses SET
                age_min = COALESCE(age_min, ?),
                age_max = COALESCE(age_max, ?),
                course_level = COALESCE(course_level, ?),
                updated_at_utc = ?
            WHERE course_id = ?
            """,
            (age_min, age_max, course_level, now_utc, row["course_id"]),
        )
        return row["course_id"]

    course_id = f"crs_{brand_id[:3]}_{sha256_text(brand_id + '|' + norm_name + '|' + delivery_mode)[:10]}"
    conn.execute(
        """
        INSERT INTO courses (
            course_id, brand_id, course_name, normalized_name, course_category,
            is_target_youth_english, age_min, age_max, course_level, delivery_mode,
            created_at_utc, updated_at_utc
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            course_id,
            brand_id,
            course_name.strip(),
            norm_name,
            course_category,
            int(is_target),
            age_min,
            age_max,
            course_level,
            delivery_mode,
            now_utc,
            now_utc,
        ),
    )
    return course_id


def _ensure_class_evidence(conn: sqlite3.Connection, cand: ClassCandidate, now_utc: str) -> str:
    payload_str = json.dumps(cand.raw_payload, ensure_ascii=False, sort_keys=True)
    ident = cand.source_class_id or cand.class_code or cand.class_name
    content_hash = sha256_text(f"class|{cand.source_id}|{ident}|{payload_str}")
    row = conn.execute("SELECT evidence_id FROM evidence WHERE content_hash = ?", (content_hash,)).fetchone()
    if row:
        return row["evidence_id"]
    evidence_id = f"ev_{uuid.uuid4().hex[:12]}"
    conn.execute(
        """
        INSERT INTO evidence (evidence_id, source_id, source_url, content_hash, summary, raw_payload_json, collected_at_utc)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            evidence_id,
            cand.source_id,
            cand.source_url or f"local://{cand.source_id}",
            content_hash,
            cand.evidence_summary or f"{cand.source_id}: {cand.class_name}",
            payload_str,
            now_utc,
        ),
    )
    return evidence_id


def _record_class_snapshot_if_changed(
    conn: sqlite3.Connection,
    class_id: str,
    run_id: str,
    now_utc: str,
    change_summary: str,
) -> None:
    row = conn.execute(
        """
        SELECT enrollment_status, actual_start_status, remaining_seats, price_cny, start_date
        FROM classes WHERE class_id = ?
        """,
        (class_id,),
    ).fetchone()
    if not row:
        return
    snap_hash = sha256_text(
        f"{row['enrollment_status']}|{row['actual_start_status']}|{row['remaining_seats']}|{row['price_cny']}|{row['start_date']}"
    )
    last = conn.execute(
        "SELECT snapshot_hash FROM class_snapshots WHERE class_id = ? ORDER BY observed_at_utc DESC LIMIT 1",
        (class_id,),
    ).fetchone()
    if last and last["snapshot_hash"] == snap_hash:
        return

    conn.execute(
        """
        INSERT INTO class_snapshots (
            snapshot_id, class_id, run_id, enrollment_status, actual_start_status,
            remaining_seats, price_cny, start_date, change_summary, snapshot_hash, observed_at_utc
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            f"cls_snap_{uuid.uuid4().hex[:10]}",
            class_id,
            run_id,
            row["enrollment_status"],
            row["actual_start_status"],
            row["remaining_seats"],
            row["price_cny"],
            row["start_date"],
            change_summary,
            snap_hash,
            now_utc,
        ),
    )


def ingest_class_candidates(
    conn: sqlite3.Connection,
    source_id: str,
    candidates: list[ClassCandidate],
    status: Literal["success", "partial", "failed"] = "success",
    requests_made: int = 0,
    error_message: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """幂等写入课程与班级记录、跨来源映射与变化快照。"""
    now_utc = utc_now_iso()
    run_id = f"run_{uuid.uuid4().hex[:12]}"

    conn.execute(
        """
        INSERT INTO collection_runs (
            run_id, source_id, started_at_utc, status, requests_made, records_fetched, is_dry_run
        )
        VALUES (?, ?, ?, 'running', ?, ?, ?)
        """,
        (run_id, source_id, now_utc, requests_made, len(candidates), int(dry_run)),
    )

    inserted = 0
    updated = 0
    excluded_non_target = 0

    if not dry_run and candidates:
        for cand in candidates:
            is_target, cat_id, delivery_mode = classify_course(
                f"{cand.course_name} {cand.class_name}",
                explicit_category=cand.course_category,
                explicit_delivery_mode=cand.delivery_mode,
            )
            if not is_target:
                excluded_non_target += 1

            age_min, age_max = cand.age_min, cand.age_max
            if age_min is None and age_max is None:
                age_min, age_max = parse_age_range(f"{cand.course_name} {cand.class_name}")

            start_iso = parse_date_iso(cand.start_date)
            end_iso = parse_date_iso(cand.end_date)
            quarter = date_to_natural_quarter(start_iso)
            season = cand.enrollment_season or infer_enrollment_season(cand.class_name, start_iso)
            campus_id = _resolve_campus_id(conn, cand)
            norm_course = normalize_course_name(cand.course_name)

            course_id = _ensure_course(
                conn,
                cand.brand_id,
                cand.course_name,
                cat_id,
                is_target,
                age_min,
                age_max,
                cand.course_level,
                delivery_mode,
                now_utc,
            )
            evidence_id = _ensure_class_evidence(conn, cand, now_utc)
            unit_price = (
                round(cand.price_cny / cand.total_lessons, 2)
                if cand.price_cny is not None and cand.total_lessons is not None and cand.total_lessons > 0
                else None
            )
            comp_key = build_composite_identity_key(
                cand.brand_id, campus_id, norm_course, start_iso, cand.weekday, cand.start_time, cand.course_level
            )

            # 确定性查找已有班级（1. 来源班号映射 -> 2. 同品牌独立班号 -> 3. 齐全字段复合键）
            matched_id: str | None = None
            if cand.source_class_id:
                m = conn.execute(
                    "SELECT class_id FROM class_source_mappings WHERE source_id = ? AND source_class_id = ?",
                    (source_id, cand.source_class_id),
                ).fetchone()
                if m:
                    matched_id = m["class_id"]

            if not matched_id and cand.class_code:
                m = conn.execute(
                    "SELECT class_id FROM classes WHERE brand_id = ? AND class_code = ?",
                    (cand.brand_id, cand.class_code.strip()),
                ).fetchone()
                if m:
                    matched_id = m["class_id"]

            if not matched_id and comp_key:
                m = conn.execute(
                    "SELECT class_id FROM classes WHERE composite_identity_key = ?",
                    (comp_key,),
                ).fetchone()
                if m:
                    matched_id = m["class_id"]

            if matched_id:
                existing = conn.execute("SELECT * FROM classes WHERE class_id = ?", (matched_id,)).fetchone()
                # 注意：绝不因为下架/满班/过开课日自动升级为 confirmed_started 或 A 级，仅接受显式更高等级证据
                new_conf = (
                    cand.confidence_level
                    if CONFIDENCE_RANK[cand.confidence_level] > CONFIDENCE_RANK[existing["confidence_level"]]
                    else existing["confidence_level"]
                )
                new_actual = (
                    cand.actual_start_status
                    if ACTUAL_START_RANK[cand.actual_start_status] > ACTUAL_START_RANK[existing["actual_start_status"]]
                    else existing["actual_start_status"]
                )
                # 若明确标注取消，允许覆盖 planned/postponed
                if cand.actual_start_status == "cancelled":
                    new_actual = "cancelled"

                conn.execute(
                    """
                    UPDATE classes SET
                        campus_id = COALESCE(campus_id, ?),
                        end_date = COALESCE(?, end_date),
                        remaining_seats = COALESCE(?, remaining_seats),
                        price_cny = COALESCE(?, price_cny),
                        unit_price_cny = COALESCE(?, unit_price_cny),
                        enrollment_status = CASE WHEN ? != 'unknown' THEN ? ELSE enrollment_status END,
                        actual_start_status = ?,
                        confidence_level = ?,
                        last_seen_at_utc = ?,
                        collected_at_utc = ?,
                        evidence_id = ?,
                        updated_at_utc = ?
                    WHERE class_id = ?
                    """,
                    (
                        campus_id,
                        end_iso,
                        cand.remaining_seats,
                        cand.price_cny,
                        unit_price,
                        cand.enrollment_status,
                        cand.enrollment_status,
                        new_actual,
                        new_conf,
                        now_utc,
                        now_utc,
                        evidence_id,
                        now_utc,
                        matched_id,
                    ),
                )
                updated += 1
                _record_class_snapshot_if_changed(conn, matched_id, run_id, now_utc, f"状态/信息更新 ({source_id})")
                class_id = matched_id
            else:
                class_id = f"cls_{cand.brand_id[:3]}_{uuid.uuid4().hex[:10]}"
                conn.execute(
                    """
                    INSERT INTO classes (
                        class_id, brand_id, campus_id, course_id, class_code, class_name,
                        course_category, is_target_youth_english, age_min, age_max, course_level,
                        delivery_mode, start_date, end_date, first_start_quarter, enrollment_season,
                        weekday, start_time, end_time, total_lessons, lesson_duration_min,
                        weekly_frequency, price_cny, unit_price_cny, capacity, remaining_seats,
                        enrollment_status, actual_start_status, composite_identity_key,
                        confidence_level, verification_status, source_url,
                        first_seen_at_utc, last_seen_at_utc, collected_at_utc, evidence_id, updated_at_utc
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        class_id,
                        cand.brand_id,
                        campus_id,
                        course_id,
                        cand.class_code.strip() if cand.class_code else None,
                        cand.class_name.strip(),
                        cat_id,
                        int(is_target),
                        age_min,
                        age_max,
                        cand.course_level,
                        delivery_mode,
                        start_iso,
                        end_iso,
                        quarter,
                        season,
                        cand.weekday,
                        cand.start_time,
                        cand.end_time,
                        cand.total_lessons,
                        cand.lesson_duration_min,
                        cand.weekly_frequency,
                        cand.price_cny,
                        unit_price,
                        cand.capacity,
                        cand.remaining_seats,
                        cand.enrollment_status,
                        cand.actual_start_status,
                        comp_key,
                        cand.confidence_level,
                        cand.verification_status,
                        cand.source_url,
                        now_utc,
                        now_utc,
                        now_utc,
                        evidence_id,
                        now_utc,
                    ),
                )
                inserted += 1
                _record_class_snapshot_if_changed(conn, class_id, run_id, now_utc, f"首次录入 ({source_id})")

            if cand.source_class_id:
                conn.execute(
                    """
                    INSERT INTO class_source_mappings (
                        mapping_id, class_id, source_id, source_class_id, source_url, first_seen_at_utc, last_seen_at_utc
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(source_id, source_class_id) DO UPDATE SET
                        last_seen_at_utc = excluded.last_seen_at_utc
                    """,
                    (
                        f"csm_{uuid.uuid4().hex[:10]}",
                        class_id,
                        source_id,
                        cand.source_class_id,
                        cand.source_url,
                        now_utc,
                        now_utc,
                    ),
                )

    finished_utc = utc_now_iso()
    conn.execute(
        """
        UPDATE collection_runs SET
            finished_at_utc = ?,
            status = ?,
            records_inserted = ?,
            records_updated = ?,
            error_message = ?
        WHERE run_id = ?
        """,
        (finished_utc, status, inserted, updated, error_message, run_id),
    )
    conn.commit()
    return {
        "run_id": run_id,
        "source_id": source_id,
        "status": status,
        "fetched": len(candidates),
        "inserted": inserted,
        "updated": updated,
        "excluded_non_target": excluded_non_target,
        "error_message": error_message,
    }


def export_classes_csv(conn: sqlite3.Connection, out_path: Path) -> int:
    """导出 UTF-8-BOM 班级清单 CSV（缺失值留空不填 0，时间转为北京时间）。"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows = conn.execute(
        """
        SELECT
            cl.class_id, b.name_zh AS brand_name, cp.canonical_name AS campus_name,
            cp.district_name_zh, cl.class_code, cl.class_name, cl.course_category,
            cl.is_target_youth_english, cl.age_min, cl.age_max, cl.course_level,
            cl.delivery_mode, cl.start_date, cl.end_date, cl.first_start_quarter,
            cl.enrollment_season, cl.weekday, cl.start_time, cl.end_time,
            cl.total_lessons, cl.lesson_duration_min, cl.weekly_frequency,
            cl.price_cny, cl.unit_price_cny, cl.capacity, cl.remaining_seats,
            cl.enrollment_status, cl.actual_start_status, cl.confidence_level,
            cl.verification_status, cl.source_url, cl.last_seen_at_utc
        FROM classes cl
        JOIN brands b ON b.brand_id = cl.brand_id
        LEFT JOIN campuses cp ON cp.campus_id = cl.campus_id
        ORDER BY cl.brand_id, cl.first_start_quarter, cl.start_date
        """
    ).fetchall()

    fieldnames = [
        "class_id", "brand_name", "campus_name", "district_name_zh", "class_code", "class_name",
        "course_category", "is_target_youth_english", "age_min", "age_max", "course_level",
        "delivery_mode", "start_date", "end_date", "first_start_quarter", "enrollment_season",
        "weekday", "start_time", "end_time", "total_lessons", "lesson_duration_min",
        "weekly_frequency", "price_cny", "unit_price_cny", "capacity", "remaining_seats",
        "enrollment_status", "actual_start_status", "confidence_level", "verification_status",
        "source_url", "last_seen_bj",
    ]
    with out_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            d = {k: ("" if r[k] is None else r[k]) for k in fieldnames if k != "last_seen_bj"}
            d["last_seen_bj"] = to_beijing_time_str(r["last_seen_at_utc"])
            writer.writerow(d)
    return len(rows)
