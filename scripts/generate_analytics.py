"""
EduIntel Phase 4 统计分析、容量估算与前端只读快照导出脚本。
输出：
  - data/exports/dashboard_snapshot.json （供 Phase 5 前端静态直读，不含任何密钥或私有原始证据）
  - data/exports/estimation_summary.csv  （三情景经营容量估算区间表，明确标注 D 级估算）
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analytics.anomaly import detect_anomalies
from analytics.estimation import get_brand_capacity_estimations, seed_default_estimation_parameters
from analytics.metrics import get_campus_overview, get_quarterly_class_metrics
from database.db import DEFAULT_DB_PATH, init_db, seed_reference_data, utc_now_iso
from pipeline.ingest import to_beijing_time_str


def build_dashboard_snapshot(conn) -> dict:
    now_utc = utc_now_iso()
    campus_overview = get_campus_overview(conn)
    quarterly = get_quarterly_class_metrics(conn)
    estimation_candidate = get_brand_capacity_estimations(conn, campus_basis="candidate")
    anomalies = detect_anomalies(conn)

    sources = [
        dict(r)
        for r in conn.execute(
            """
            SELECT source_id, brand_id, source_name, source_type, collector_type,
                   verification_status, reliability_level, last_success_at_utc
            FROM sources ORDER BY source_id
            """
        ).fetchall()
    ]
    for s in sources:
        s["last_success_bj"] = to_beijing_time_str(s["last_success_at_utc"])

    recent_runs = [
        dict(r)
        for r in conn.execute(
            """
            SELECT run_id, source_id, started_at_utc, finished_at_utc, status,
                   requests_made, records_fetched, records_inserted, records_updated, error_message
            FROM collection_runs
            WHERE is_dry_run = 0
            ORDER BY started_at_utc DESC
            LIMIT 20
            """
        ).fetchall()
    ]
    for r in recent_runs:
        r["started_bj"] = to_beijing_time_str(r["started_at_utc"])

    campuses = [
        dict(r)
        for r in conn.execute(
            """
            SELECT c.campus_id, c.brand_id, b.name_zh AS brand_name,
                   c.district_id, c.district_name_zh, c.canonical_name,
                   c.raw_address, c.phone, c.longitude, c.latitude,
                   c.operating_status, c.english_business_status,
                   c.confidence_level, c.verification_status, c.last_seen_at_utc
            FROM campuses c
            JOIN brands b ON b.brand_id = c.brand_id
            ORDER BY c.brand_id, c.district_id, c.canonical_name
            """
        ).fetchall()
    ]
    for c in campuses:
        c["last_seen_bj"] = to_beijing_time_str(c["last_seen_at_utc"])

    classes = [
        dict(r)
        for r in conn.execute(
            """
            SELECT cl.class_id, cl.brand_id, b.name_zh AS brand_name,
                   cp.canonical_name AS campus_name, cp.district_name_zh,
                   cl.class_code, cl.class_name, cl.course_category,
                   cl.is_target_youth_english, cl.age_min, cl.age_max, cl.course_level,
                   cl.delivery_mode, cl.start_date, cl.end_date, cl.first_start_quarter,
                   cl.enrollment_season, cl.weekday, cl.start_time, cl.end_time,
                   cl.total_lessons, cl.price_cny, cl.unit_price_cny,
                   cl.capacity, cl.remaining_seats, cl.enrollment_status,
                   cl.actual_start_status, cl.confidence_level, cl.verification_status,
                   cl.source_url, cl.last_seen_at_utc
            FROM classes cl
            JOIN brands b ON b.brand_id = cl.brand_id
            LEFT JOIN campuses cp ON cp.campus_id = cl.campus_id
            ORDER BY cl.first_start_quarter DESC, cl.start_date DESC
            """
        ).fetchall()
    ]

    return {
        "generated_at_utc": now_utc,
        "generated_at_bj": to_beijing_time_str(now_utc),
        "city": "广州市",
        "campus_overview": campus_overview,
        "quarterly_classes": quarterly,
        "capacity_estimation": estimation_candidate,
        "anomalies": anomalies,
        "sources": sources,
        "recent_runs": recent_runs,
        "campuses": campuses,
        "classes": classes,
    }


def export_estimation_csv(estimation: dict, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "brand_id",
        "brand_name",
        "data_type",
        "confidence_level",
        "campus_basis",
        "effective_campuses_used",
        "scenario",
        "weekly_target_english_sessions",
        "estimated_active_classes",
        "estimated_quarterly_new_classes",
        "param_source",
    ]
    with out_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for b in estimation["by_brand"]:
            for sc_name, sc in b["scenarios"].items():
                writer.writerow(
                    {
                        "brand_id": b["brand_id"],
                        "brand_name": b["brand_name"],
                        "data_type": "estimated (D级估算，非真实经营数据)",
                        "confidence_level": "D",
                        "campus_basis": b["campus_basis"],
                        "effective_campuses_used": b["effective_campuses_used"],
                        "scenario": sc_name,
                        "weekly_target_english_sessions": sc["weekly_target_english_sessions"],
                        "estimated_active_classes": sc["estimated_active_classes"],
                        "estimated_quarterly_new_classes": sc["estimated_quarterly_new_classes"],
                        "param_source": sc["param_source"],
                    }
                )


def main() -> None:
    conn = init_db(DEFAULT_DB_PATH)
    seed_reference_data(conn, PROJECT_ROOT / "config")
    seed_default_estimation_parameters(conn)

    snapshot = build_dashboard_snapshot(conn)
    exports_dir = PROJECT_ROOT / "data" / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)

    json_path = exports_dir / "dashboard_snapshot.json"
    json_text = json.dumps(snapshot, ensure_ascii=False, indent=2)
    json_path.write_text(json_text, encoding="utf-8")

    # 同步一份至前端静态资源目录，供 Vue 3 看板直接读取
    fe_data_dir = PROJECT_ROOT / "frontend" / "public" / "data"
    fe_data_dir.mkdir(parents=True, exist_ok=True)
    (fe_data_dir / "dashboard_snapshot.json").write_text(json_text, encoding="utf-8")

    est_csv_path = exports_dir / "estimation_summary.csv"
    export_estimation_csv(snapshot["capacity_estimation"], est_csv_path)

    print(f"已生成前端统计快照: {json_path}")
    print(f"已导出三情景估算表: {est_csv_path}")
    print("\n=== 三情景经营容量估算区间摘要（D级估算，非真实经营数据） ===")
    for b in snapshot["capacity_estimation"]["by_brand"]:
        print(
            f"  - {b['brand_name']} (基于{b['effective_campuses_used']}个候选校区): "
            f"在读班级估算区间={b['active_classes_range']}, 季度新增开班估算区间={b['quarterly_new_classes_range']}"
        )
    print(f"\n异常与提醒项 ({len(snapshot['anomalies'])} 条):")
    for a in snapshot["anomalies"]:
        print(f"  [{a['severity'].upper()}] {a['code']}: {a['message']}")


if __name__ == "__main__":
    main()
