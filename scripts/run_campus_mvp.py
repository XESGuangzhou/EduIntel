"""
EduIntel Phase 2 校区采集 MVP 一键运行脚本。
用法示例:
  .venv\\Scripts\\python.exe scripts/run_campus_mvp.py --source all --max-requests 30 --export-csv
  .venv\\Scripts\\python.exe scripts/run_campus_mvp.py --source amap --dry-run --max-requests 10
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from collectors.maps.amap_poi import AmapPoiCollector
from collectors.websites.xdf_gz_ynmap import XdfGzYnmapCollector
from database.db import DEFAULT_DB_PATH, init_db, seed_reference_data
from pipeline.ingest import export_campuses_csv, ingest_campus_result


def load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def print_db_summary(conn) -> None:
    print("\n=== 广州校区底表统计摘要 ===")
    rows = conn.execute(
        """
        SELECT b.name_zh AS brand,
               COUNT(*) AS total,
               SUM(CASE WHEN c.verification_status = 'verified' THEN 1 ELSE 0 END) AS verified_cnt,
               SUM(CASE WHEN c.english_business_status = 'confirmed' THEN 1 ELSE 0 END) AS eng_confirmed
        FROM campuses c
        JOIN brands b ON b.brand_id = c.brand_id
        GROUP BY c.brand_id
        ORDER BY total DESC
        """
    ).fetchall()
    for r in rows:
        print(f"  - {r['brand']}: 候选={r['total']}, 已官网核实={r['verified_cnt']}, 明确英语业务={r['eng_confirmed']}")

    dist_rows = conn.execute(
        """
        SELECT COALESCE(district_name_zh, '未识别') AS dist, COUNT(*) AS cnt
        FROM campuses GROUP BY dist ORDER BY cnt DESC
        """
    ).fetchall()
    dist_str = ", ".join(f"{r['dist']}:{r['cnt']}" for r in dist_rows)
    print(f"  各行政区分布: {dist_str}")

    rev_cnt = conn.execute("SELECT COUNT(*) AS c FROM review_queue WHERE status = 'pending'").fetchone()["c"]
    print(f"  待人工核实冲突队列 (review_queue): {rev_cnt} 条")


def main() -> None:
    parser = argparse.ArgumentParser(description="EduIntel Phase 2 校区采集 MVP")
    parser.add_argument("--source", choices=["amap", "xdf", "all"], default="all")
    parser.add_argument("--max-requests", type=int, default=35, help="高德 API 单次运行硬预算上限")
    parser.add_argument("--max-pages", type=int, default=5, help="每个关键词最多翻页数 (每页25条)")
    parser.add_argument("--keyword-mode", choices=["core", "full"], default="core", help="core=省配额核心词, full=全量词")
    parser.add_argument("--dry-run", action="store_true", help="仅抓取解析不写入正式校区表")
    parser.add_argument("--export-csv", action="store_true", help="采集后导出 CSV")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    args = parser.parse_args()

    load_dotenv(PROJECT_ROOT / ".env")
    conn = init_db(args.db_path)
    seed_reference_data(conn, PROJECT_ROOT / "config")

    cache_dir = PROJECT_ROOT / "data" / "cache"
    config_dir = PROJECT_ROOT / "config"

    if args.source in ("amap", "all"):
        api_key = os.environ.get("AMAP_API_KEY", "").strip()
        if not api_key:
            print("[SKIP] 未检测到 AMAP_API_KEY，跳过高德地图采集。")
        else:
            collector = AmapPoiCollector(
                api_key=api_key,
                config_dir=config_dir,
                cache_dir=cache_dir,
                max_requests=args.max_requests,
                max_pages_per_query=args.max_pages,
                keyword_mode=args.keyword_mode,
            )
            res = collector.run()
            summary = ingest_campus_result(conn, res, dry_run=args.dry_run)
            print(f"[AMAP] {summary}")

    if args.source in ("xdf", "all"):
        xdf_collector = XdfGzYnmapCollector(cache_dir=cache_dir)
        res = xdf_collector.run()
        summary = ingest_campus_result(conn, res, dry_run=args.dry_run)
        print(f"[XDF_YNMAP] {summary}")

    print_db_summary(conn)

    if args.export_csv and not args.dry_run:
        export_path = PROJECT_ROOT / "data" / "exports" / "campuses_gz.csv"
        cnt = export_campuses_csv(conn, export_path)
        print(f"\n已导出 {cnt} 条校区记录至: {export_path}")


if __name__ == "__main__":
    main()
