"""Phase 3 课程分类、班级去重、快照、缺失值与人工导入自动化测试。"""

from __future__ import annotations

from pathlib import Path

from collectors.base import CampusCandidate, CollectorResult
from collectors.manual.csv_importer import load_classes_from_csv
from database.db import PROJECT_ROOT, init_db, seed_reference_data
from pipeline.class_ingest import ClassCandidate, export_classes_csv, ingest_class_candidates
from pipeline.course_classifier import (
    classify_course,
    date_to_natural_quarter,
    infer_enrollment_season,
    parse_age_range,
    parse_date_iso,
)
from pipeline.ingest import ingest_campus_result
from pipeline.normalize import normalize_address


def test_course_classification_and_exclusions() -> None:
    # 目标青少儿英语线下班课
    assert classify_course("剑桥KET冲刺线下小班") == (True, "cambridge_ket_pet_fce", "offline_class")
    assert classify_course("自然拼读Phonics启蒙面授班") == (True, "phonics", "offline_class")
    # 线上与1对1单独分类
    assert classify_course("少儿英语1对1定制课") == (True, "kids_english", "one_on_one")
    assert classify_course("英语口语线上直播班") == (True, "oral_english", "online")
    # 严格排除成人/大学/四六级/考研英语
    assert classify_course("大学英语四六级冲刺线下班")[0] is False
    assert classify_course("成人零基础职场英语面授班")[0] is False
    assert classify_course("2027考研英语全程班")[0] is False


def test_date_quarter_season_and_age_parsing() -> None:
    assert parse_date_iso("2026年9月5日") == "2026-09-05"
    assert parse_date_iso("2027/1/15") == "2027-01-15"
    assert parse_date_iso("待定") is None

    assert date_to_natural_quarter("2026-03-31") == "2026Q1"
    assert date_to_natural_quarter("2026-06-01") == "2026Q2"
    assert date_to_natural_quarter("2026-09-05") == "2026Q3"
    assert date_to_natural_quarter("2026-12-10") == "2026Q4"
    assert date_to_natural_quarter(None) is None

    assert infer_enrollment_season("2027寒假KET精讲班", "2027-01-20") == "winter"
    assert infer_enrollment_season("剑桥基础班", "2026-09-05") == "autumn"
    assert parse_age_range("少儿英语素养(6-9岁)") == (6, 9)
    assert parse_age_range("剑桥PET班") == (None, None)


def test_class_dedup_missing_key_snapshots_and_cancelled(tmp_path: Path) -> None:
    conn = init_db(tmp_path / "phase3.db")
    seed_reference_data(conn, PROJECT_ROOT / "config")

    # 先写入 1 个真实结构的校区用于关联
    campus = CampusCandidate(
        brand_id="new_oriental",
        source_id="xdf_gz_ynmap",
        source_campus_id="xdf_test_01",
        source_url="https://gz.xdf.cn/zhuanti/ynmap/index.html",
        district_id="yuexiu",
        district_name_zh="越秀区",
        name="广州新东方(东山口校区)",
        raw_address="广州市越秀区署前路33号4楼",
        normalized_address=normalize_address("广州市越秀区署前路33号4楼"),
        operating_status="active",
        confidence_level="B",
        verification_status="verified",
    )
    ingest_campus_result(conn, CollectorResult(source_id="xdf_gz_ynmap", records=[campus]))
    campus_id = conn.execute("SELECT campus_id FROM campuses LIMIT 1").fetchone()["campus_id"]

    # 1. 带独立班号的跨季度班级（2026-09-05 开课，2027-01-10 结课 -> 仅归属首次开课季度 2026Q3）
    cl1 = ClassCandidate(
        brand_id="new_oriental",
        source_id="manual_import_csv",
        class_code="GZ26Q3KET01",
        campus_id=campus_id,
        course_name="剑桥KET周末小班",
        class_name="2026秋季剑桥KET周末线下小班",
        delivery_mode="offline_class",
        start_date="2026-09-05",
        end_date="2027-01-10",
        weekday="周六",
        start_time="09:00",
        end_time="11:00",
        total_lessons=16,
        price_cny=3200.0,
        capacity=12,
        remaining_seats=4,
        enrollment_status="enrolling",
        actual_start_status="planned",
        confidence_level="B",
    )
    r1 = ingest_class_candidates(conn, "manual_import_csv", [cl1])
    assert r1["inserted"] == 1
    row = conn.execute("SELECT first_start_quarter, unit_price_cny, age_min FROM classes WHERE class_code = 'GZ26Q3KET01'").fetchone()
    assert row["first_start_quarter"] == "2026Q3"
    assert row["unit_price_cny"] == 200.0
    assert row["age_min"] is None  # 缺失值严格保持 NULL

    # 重复写入相同状态 -> 幂等，不新增快照
    ingest_class_candidates(conn, "manual_import_csv", [cl1])
    assert conn.execute("SELECT COUNT(*) FROM classes").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM class_snapshots").fetchone()[0] == 1

    # 2. 满班/下架绝不自动升级为 confirmed_started 或 A 级，但会记录变化快照
    cl1_full = cl1.model_copy(update={"remaining_seats": 0, "enrollment_status": "full"})
    ingest_class_candidates(conn, "manual_import_csv", [cl1_full])
    row2 = conn.execute("SELECT actual_start_status, confidence_level, remaining_seats FROM classes WHERE class_code = 'GZ26Q3KET01'").fetchone()
    assert row2["actual_start_status"] == "planned"
    assert row2["confidence_level"] == "B"
    assert row2["remaining_seats"] == 0
    assert conn.execute("SELECT COUNT(*) FROM class_snapshots").fetchone()[0] == 2

    # 3. 明确取消班级 -> 正确标记 cancelled 并留快照
    cl1_cancel = cl1.model_copy(update={"actual_start_status": "cancelled", "enrollment_status": "closed"})
    ingest_class_candidates(conn, "manual_import_csv", [cl1_cancel])
    assert conn.execute("SELECT actual_start_status FROM classes WHERE class_code = 'GZ26Q3KET01'").fetchone()[0] == "cancelled"
    assert conn.execute("SELECT COUNT(*) FROM class_snapshots").fetchone()[0] == 3

    # 4. 关键字段缺失（无班号、无开课日、无时段）时，两条记录绝不强行合并！
    incomplete_a = ClassCandidate(
        brand_id="xinghuo",
        source_id="manual_import_csv",
        course_name="星火少儿英语素养班",
        class_name="星火少儿英语素养班A",
        delivery_mode="offline_class",
    )
    incomplete_b = ClassCandidate(
        brand_id="xinghuo",
        source_id="manual_import_csv",
        course_name="星火少儿英语素养班",
        class_name="星火少儿英语素养班B",
        delivery_mode="offline_class",
    )
    ingest_class_candidates(conn, "manual_import_csv", [incomplete_a, incomplete_b])
    assert conn.execute("SELECT COUNT(*) FROM classes WHERE brand_id = 'xinghuo'").fetchone()[0] == 2


def test_manual_csv_importer_and_export(tmp_path: Path) -> None:
    conn = init_db(tmp_path / "csv_test.db")
    seed_reference_data(conn, PROJECT_ROOT / "config")

    csv_file = tmp_path / "sample_brochure.csv"
    csv_file.write_text(
        "brand_id,campus_name,class_code,course_name,class_name,course_category,age_min,age_max,course_level,delivery_mode,start_date,end_date,enrollment_season,weekday,start_time,end_time,total_lessons,lesson_duration_min,weekly_frequency,price_cny,capacity,remaining_seats,enrollment_status,actual_start_status,confidence_level,verification_status,source_url,evidence_summary\n"
        "英孚教育,天河领展广场中心,EF-GZ-001,Small Stars 幼儿英语(3-6岁),2026秋季Small Stars线下小班,,3,6,SS1,offline_class,2026-09-12,2027-01-16,autumn,周六,10:00,11:30,18,90,1,,10,,enrolling,planned,B,verified,local://poster1.jpg,2026秋广州英孚招生简章\n",
        encoding="utf-8-sig",
    )
    cands = load_classes_from_csv(csv_file)
    assert len(cands) == 1
    assert cands[0].brand_id == "ef"
    assert cands[0].price_cny is None  # 留空保持 None，不填 0
    assert cands[0].remaining_seats is None

    res = ingest_class_candidates(conn, "manual_import_csv", cands)
    assert res["inserted"] == 1

    out_csv = tmp_path / "classes_out.csv"
    cnt = export_classes_csv(conn, out_csv)
    assert cnt == 1
    assert "EF-GZ-001" in out_csv.read_text(encoding="utf-8-sig")
