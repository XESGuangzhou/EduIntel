"""Phase 4 季度统计、可比性保护、三情景容量估算与异常检测自动化测试。"""

from __future__ import annotations

from pathlib import Path

from analytics.anomaly import detect_anomalies
from analytics.estimation import (
    EstimationParams,
    compute_capacity_estimation,
    get_brand_capacity_estimations,
)
from analytics.metrics import get_campus_overview, get_quarterly_class_metrics
from collectors.base import CampusCandidate, CollectorResult
from database.db import PROJECT_ROOT, init_db, seed_reference_data
from pipeline.class_ingest import ClassCandidate, ingest_class_candidates
from pipeline.ingest import ingest_campus_result
from pipeline.normalize import normalize_address


def test_missing_class_data_and_comparability_guard(tmp_path: Path) -> None:
    conn = init_db(tmp_path / "m.db")
    seed_reference_data(conn, PROJECT_ROOT / "config")

    # 仅导入新东方 2 个真实班级（1 个线下、1 个线上），星火和英孚暂无班级数据
    c_offline = ClassCandidate(
        brand_id="new_oriental",
        source_id="manual_import_csv",
        class_code="XDF-01",
        course_name="剑桥KET线下小班",
        class_name="2026Q3剑桥KET线下班",
        delivery_mode="offline_class",
        start_date="2026-09-05",
        end_date="2027-01-10",
        actual_start_status="planned",
    )
    c_online = ClassCandidate(
        brand_id="new_oriental",
        source_id="manual_import_csv",
        class_code="XDF-02",
        course_name="少儿英语线上直播班",
        class_name="2026Q3少儿英语线上班",
        delivery_mode="online",
        start_date="2026-09-06",
    )
    ingest_class_candidates(conn, "manual_import_csv", [c_offline, c_online])

    q = get_quarterly_class_metrics(conn)
    assert q["has_any_real_class_data"] is True
    assert q["all_brands_comparable"] is False  # 星火与英孚缺失，不可计算三家占比

    xdf_rec = next(r for r in q["quarterly_offline_classes"] if r["brand_id"] == "new_oriental" and r["quarter"] == "2026Q3")
    ef_rec = next(r for r in q["quarterly_offline_classes"] if r["brand_id"] == "ef" and r["quarter"] == "2026Q3")

    # 线上课绝不混入线下班课计数
    assert xdf_rec["planned_classes"] == 1
    assert xdf_rec["observable_share_pct"] is None  # 不可比，必须为 None
    assert len(q["non_offline_classes"]) == 1 and q["non_offline_classes"][0]["delivery_mode"] == "online"

    # 缺失品牌必须为 None/missing，绝不填 0
    assert ef_rec["data_state"] == "missing"
    assert ef_rec["planned_classes"] is None


def test_capacity_estimation_formula_and_intervals(tmp_path: Path) -> None:
    params = EstimationParams(
        avg_classrooms_per_campus=10.0,
        effective_teaching_days_per_week=4.0,
        slots_per_classroom_per_day=3.0,
        classroom_utilization_rate=0.5,
        target_english_class_share=0.5,
        weekly_frequency_per_class=1.0,
        effective_teaching_weeks_per_quarter=12.0,
        avg_course_cycle_weeks=16.0,
    )
    # 10 campuses * 10 * 4 * 3 * 0.5 * 0.5 = 300 sessions/week -> 300 active -> 225 quarterly new
    res = compute_capacity_estimation(10, params)
    assert res["weekly_target_english_sessions"] == 300.0
    assert res["estimated_active_classes"] == 300.0
    assert res["estimated_quarterly_new_classes"] == 225.0

    conn = init_db(tmp_path / "est.db")
    seed_reference_data(conn, PROJECT_ROOT / "config")
    ef_campus = CampusCandidate(
        brand_id="ef",
        source_id="amap_poi_gz",
        source_campus_id="B_EF_1",
        source_url="https://www.amap.com/place/B_EF_1",
        district_id="tianhe",
        district_name_zh="天河区",
        name="英孚教育(天河中心)",
        raw_address="广州市天河区马场路36号",
        normalized_address=normalize_address("广州市天河区马场路36号"),
        amap_poi_id="B_EF_1",
    )
    ingest_campus_result(conn, CollectorResult(source_id="amap_poi_gz", records=[ef_campus]))

    est = get_brand_capacity_estimations(conn, campus_basis="candidate")
    assert est["data_type"] == "estimated"
    assert est["confidence_level"] == "D"
    ef_est = next(b for b in est["by_brand"] if b["brand_id"] == "ef")
    assert ef_est["effective_campuses_used"] == 1
    assert ef_est["active_classes_range"][0] < ef_est["active_classes_range"][1]


def test_anomaly_detector_and_campus_overview(tmp_path: Path) -> None:
    conn = init_db(tmp_path / "anom.db")
    seed_reference_data(conn, PROJECT_ROOT / "config")

    # 模拟一次失败采集
    ingest_campus_result(
        conn,
        CollectorResult(source_id="xdf_gz_ynmap", status="failed", records=[], error_message="HTTP 503"),
    )
    anomalies = detect_anomalies(conn)
    codes = {a["code"] for a in anomalies}
    assert "COLLECTION_RUN_FAILED" in codes
    assert "REAL_CLASS_DATA_MISSING" in codes

    overview = get_campus_overview(conn)
    assert overview["totals"]["districts_total"] == 11
    assert overview["totals"]["candidate_campuses"] == 0
