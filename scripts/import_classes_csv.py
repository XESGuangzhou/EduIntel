"""
EduIntel Phase 3 人工核实与招生简章 CSV 一键导入脚本。
用法示例:
  .venv\\Scripts\\python.exe scripts/import_classes_csv.py --file path/to/brochure.csv --dry-run
  .venv\\Scripts\\python.exe scripts/import_classes_csv.py --file path/to/brochure.csv --export-csv
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from collectors.manual.csv_importer import load_classes_from_csv
from database.db import DEFAULT_DB_PATH, init_db, seed_reference_data
from pipeline.class_ingest import export_classes_csv, ingest_class_candidates


def main() -> None:
    parser = argparse.ArgumentParser(description="导入人工核实或招生简章班级 CSV")
    parser.add_argument("--file", type=Path, required=True, help="待导入的 CSV 文件路径")
    parser.add_argument("--source-id", default="manual_import_csv")
    parser.add_argument("--dry-run", action="store_true", help="仅解析校验，不写入正式表")
    parser.add_argument("--export-csv", action="store_true", help="导入后导出全量班级 CSV")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    args = parser.parse_args()

    if not args.file.exists():
        print(f"[ERROR] 文件不存在: {args.file}")
        sys.exit(1)

    conn = init_db(args.db_path)
    seed_reference_data(conn, PROJECT_ROOT / "config")

    candidates = load_classes_from_csv(args.file, source_id=args.source_id)
    summary = ingest_class_candidates(conn, source_id=args.source_id, candidates=candidates, dry_run=args.dry_run)
    print(f"[IMPORT] {summary}")

    if args.export_csv and not args.dry_run:
        out_path = PROJECT_ROOT / "data" / "exports" / "classes_gz.csv"
        cnt = export_classes_csv(conn, out_path)
        print(f"已导出 {cnt} 条班级记录至: {out_path}")


if __name__ == "__main__":
    main()
