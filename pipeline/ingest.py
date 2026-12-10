"""校区幂等入库、证据存证、变化快照、异常保护与 CSV 导出。"""

from __future__ import annotations

import csv
import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from collectors.base import CampusCandidate, CollectorResult, sha256_text, utc_now_iso
from pipeline.deduplicate import resolve_campus_match

CONFIDENCE_RANK = {"A": 4, "B": 3, "C": 2, "D": 1}
STATUS_RANK = {"active": 4, "relocated": 3, "inactive": 3, "suspected_closed": 2, "unverified": 1}
ENGLISH_RANK = {"confirmed": 3, "not_available": 2, "unknown": 1}
VERIFICATION_RANK = {"verified": 3, "needs_review": 2, "unverified": 1}


def to_beijing_time_str(utc_iso: str | None) -> str:
    if not utc_iso:
        return ""
    try:
        dt = datetime.strptime(utc_iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        bj = dt + timedelta(hours=8)
        return bj.strftime("%Y-%m-%d %H:%M:%S (UTC+8)")
    except ValueError:
        return utc_iso


def _ensure_evidence(conn: sqlite3.Connection, candidate: CampusCandidate, now_utc: str) -> str:
    payload_str = json.dumps(candidate.raw_payload, ensure_ascii=False, sort_keys=True)
    content_hash = sha256_text(f"{candidate.source_id}|{candidate.source_campus_id}|{payload_str}")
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
            candidate.source_id,
            candidate.source_url,
            content_hash,
            candidate.evidence_summary or f"{candidate.source_id}: {candidate.name}",
            payload_str,
            now_utc,
        ),
    )
    return evidence_id


def _record_snapshot_if_changed(
    conn: sqlite3.Connection,
    campus_id: str,
    run_id: str,
    now_utc: str,
    change_summary: str,
) -> None:
    campus = conn.execute(
        """
        SELECT operating_status, english_business_status, canonical_name, normalized_address, phone
        FROM campuses WHERE campus_id = ?
        """,
        (campus_id,),
    ).fetchone()
    if not campus:
        return
    snap_hash = sha256_text(
        f"{campus['operating_status']}|{campus['english_business_status']}|"
        f"{campus['canonical_name']}|{campus['normalized_address']}|{campus['phone'] or ''}"
    )
    last = conn.execute(
        """
        SELECT snapshot_hash FROM campus_snapshots
        WHERE campus_id = ? ORDER BY observed_at_utc DESC LIMIT 1
        """,
        (campus_id,),
    ).fetchone()
    if last and last["snapshot_hash"] == snap_hash:
        return

    conn.execute(
        """
        INSERT INTO campus_snapshots (
            snapshot_id, campus_id, run_id, operating_status, english_business_status,
            canonical_name, normalized_address, phone, change_summary, snapshot_hash, observed_at_utc
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            f"cs_{uuid.uuid4().hex[:12]}",
            campus_id,
            run_id,
            campus["operating_status"],
            campus["english_business_status"],
            campus["canonical_name"],
            campus["normalized_address"],
            campus["phone"],
            change_summary,
            snap_hash,
            now_utc,
        ),
    )


def ingest_campus_result(
    conn: sqlite3.Connection,
    result: CollectorResult,
    dry_run: bool = False,
) -> dict[str, Any]:
    """
    将采集结果幂等写入数据库。
    采集失败保护：若 result.status == 'failed' 且无记录，仅记录失败日志，绝不覆盖已有有效数据。
    """
    now_utc = utc_now_iso()
    run_id = f"run_{uuid.uuid4().hex[:12]}"

    conn.execute(
        """
        INSERT INTO collection_runs (
            run_id, source_id, started_at_utc, status, requests_made, records_fetched, is_dry_run
        )
        VALUES (?, ?, ?, 'running', ?, ?, ?)
        """,
        (run_id, result.source_id, now_utc, result.requests_made, len(result.records), int(dry_run)),
    )

    inserted = 0
    updated = 0
    reviews_added = 0

    if not dry_run and result.records:
        for cand in result.records:
            evidence_id = _ensure_evidence(conn, cand, now_utc)
            decision = resolve_campus_match(conn, cand)

            if decision.action == "merge" and decision.matched_campus_id:
                campus_id = decision.matched_campus_id
                existing = conn.execute("SELECT * FROM campuses WHERE campus_id = ?", (campus_id,)).fetchone()

                # 保守升级原则：保留更高可信度、已核实状态与已补齐字段，不降级覆盖
                new_conf = (
                    cand.confidence_level
                    if CONFIDENCE_RANK[cand.confidence_level] > CONFIDENCE_RANK[existing["confidence_level"]]
                    else existing["confidence_level"]
                )
                new_op = (
                    cand.operating_status
                    if STATUS_RANK[cand.operating_status] > STATUS_RANK[existing["operating_status"]]
                    else existing["operating_status"]
                )
                new_eng = (
                    cand.english_business_status
                    if ENGLISH_RANK[cand.english_business_status] > ENGLISH_RANK[existing["english_business_status"]]
                    else existing["english_business_status"]
                )
                new_ver = (
                    cand.verification_status
                    if VERIFICATION_RANK[cand.verification_status] > VERIFICATION_RANK[existing["verification_status"]]
                    else existing["verification_status"]
                )

                conn.execute(
                    """
                    UPDATE campuses SET
                        district_id = COALESCE(district_id, ?),
                        district_name_zh = COALESCE(district_name_zh, ?),
                        phone = COALESCE(phone, ?),
                        longitude = COALESCE(longitude, ?),
                        latitude = COALESCE(latitude, ?),
                        amap_poi_id = COALESCE(amap_poi_id, ?),
                        operating_status = ?,
                        english_business_status = ?,
                        confidence_level = ?,
                        verification_status = ?,
                        last_seen_at_utc = ?,
                        last_verified_at_utc = CASE WHEN ? = 'verified' THEN ? ELSE last_verified_at_utc END,
                        evidence_id = ?,
                        updated_at_utc = ?
                    WHERE campus_id = ?
                    """,
                    (
                        cand.district_id,
                        cand.district_name_zh,
                        cand.phone,
                        cand.longitude,
                        cand.latitude,
                        cand.amap_poi_id,
                        new_op,
                        new_eng,
                        new_conf,
                        new_ver,
                        now_utc,
                        new_ver,
                        now_utc,
                        evidence_id,
                        now_utc,
                        campus_id,
                    ),
                )
                updated += 1
                _record_snapshot_if_changed(
                    conn,
                    campus_id,
                    run_id,
                    now_utc,
                    f"来源更新 ({cand.source_id}, rule={decision.match_rule})",
                )
            else:
                campus_id = f"cmp_{cand.brand_id[:3]}_{sha256_text(cand.brand_id + '|' + cand.normalized_address + '|' + cand.source_campus_id)[:10]}"
                ver_status = "needs_review" if decision.action == "insert_and_review" else cand.verification_status
                conn.execute(
                    """
                    INSERT INTO campuses (
                        campus_id, brand_id, city_id, district_id, district_name_zh,
                        canonical_name, normalized_address, raw_address, phone,
                        longitude, latitude, amap_poi_id, operating_status,
                        english_business_status, confidence_level, verification_status,
                        first_seen_at_utc, last_seen_at_utc, last_verified_at_utc,
                        evidence_id, updated_at_utc
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        campus_id,
                        cand.brand_id,
                        cand.city_id,
                        cand.district_id,
                        cand.district_name_zh,
                        cand.name,
                        cand.normalized_address,
                        cand.raw_address,
                        cand.phone,
                        cand.longitude,
                        cand.latitude,
                        cand.amap_poi_id,
                        cand.operating_status,
                        cand.english_business_status,
                        cand.confidence_level,
                        ver_status,
                        now_utc,
                        now_utc,
                        now_utc if ver_status == "verified" else None,
                        evidence_id,
                        now_utc,
                    ),
                )
                inserted += 1
                _record_snapshot_if_changed(conn, campus_id, run_id, now_utc, f"首次发现 ({cand.source_id})")

                if decision.action == "insert_and_review" and decision.review_reason:
                    cand_key = f"campus_dup|{campus_id}|{decision.conflict_campus_id}"
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO review_queue (
                            review_id, entity_type, candidate_key, brand_id, reason, payload_json, status, created_at_utc
                        )
                        VALUES (?, 'campus', ?, ?, ?, ?, 'pending', ?)
                        """,
                        (
                            f"rev_{uuid.uuid4().hex[:10]}",
                            cand_key,
                            cand.brand_id,
                            decision.review_reason,
                            json.dumps(
                                {
                                    "new_campus_id": campus_id,
                                    "conflict_campus_id": decision.conflict_campus_id,
                                    "name": cand.name,
                                    "raw_address": cand.raw_address,
                                },
                                ensure_ascii=False,
                            ),
                            now_utc,
                        ),
                    )
                    reviews_added += 1

            # 幂等写入来源别名映射
            conn.execute(
                """
                INSERT INTO campus_aliases (
                    alias_id, campus_id, source_id, source_campus_id, alias_name, raw_address, first_seen_at_utc, last_seen_at_utc
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_id, source_campus_id) DO UPDATE SET
                    alias_name = excluded.alias_name,
                    raw_address = excluded.raw_address,
                    last_seen_at_utc = excluded.last_seen_at_utc
                """,
                (
                    f"ali_{uuid.uuid4().hex[:10]}",
                    campus_id,
                    cand.source_id,
                    cand.source_campus_id,
                    cand.name,
                    cand.raw_address,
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
        (finished_utc, result.status, inserted, updated, result.error_message, run_id),
    )

    if not dry_run and result.status in ("success", "partial") and result.records:
        conn.execute(
            "UPDATE sources SET last_success_at_utc = ? WHERE source_id = ?",
            (finished_utc, result.source_id),
        )

    conn.commit()
    return {
        "run_id": run_id,
        "source_id": result.source_id,
        "status": result.status,
        "requests_made": result.requests_made,
        "cache_hits": result.cache_hits,
        "fetched": len(result.records),
        "inserted": inserted,
        "updated": updated,
        "reviews_added": reviews_added,
        "error_message": result.error_message,
    }


def export_campuses_csv(conn: sqlite3.Connection, out_path: Path) -> int:
    """导出 UTF-8-BOM CSV（Windows Excel 直接打开不乱码），时间转为北京时间。"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows = conn.execute(
        """
        SELECT
            c.campus_id, b.name_zh AS brand_name, c.district_name_zh,
            c.canonical_name, c.raw_address, c.phone,
            c.longitude, c.latitude, c.amap_poi_id,
            c.operating_status, c.english_business_status,
            c.confidence_level, c.verification_status,
            c.first_seen_at_utc, c.last_seen_at_utc,
            e.source_id, e.source_url
        FROM campuses c
        JOIN brands b ON b.brand_id = c.brand_id
        LEFT JOIN evidence e ON e.evidence_id = c.evidence_id
        ORDER BY c.brand_id, c.district_id, c.canonical_name
        """
    ).fetchall()

    fieldnames = [
        "campus_id",
        "brand_name",
        "district_name_zh",
        "canonical_name",
        "raw_address",
        "phone",
        "longitude",
        "latitude",
        "amap_poi_id",
        "operating_status",
        "english_business_status",
        "confidence_level",
        "verification_status",
        "first_seen_bj",
        "last_seen_bj",
        "latest_source_id",
        "latest_source_url",
    ]

    with out_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(
                {
                    "campus_id": r["campus_id"],
                    "brand_name": r["brand_name"],
                    "district_name_zh": r["district_name_zh"] or "",
                    "canonical_name": r["canonical_name"],
                    "raw_address": r["raw_address"],
                    "phone": r["phone"] or "",
                    "longitude": r["longitude"] if r["longitude"] is not None else "",
                    "latitude": r["latitude"] if r["latitude"] is not None else "",
                    "amap_poi_id": r["amap_poi_id"] or "",
                    "operating_status": r["operating_status"],
                    "english_business_status": r["english_business_status"],
                    "confidence_level": r["confidence_level"],
                    "verification_status": r["verification_status"],
                    "first_seen_bj": to_beijing_time_str(r["first_seen_at_utc"]),
                    "last_seen_bj": to_beijing_time_str(r["last_seen_at_utc"]),
                    "latest_source_id": r["source_id"] or "",
                    "latest_source_url": r["source_url"] or "",
                }
            )
    return len(rows)
