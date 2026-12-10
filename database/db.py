"""SQLite 数据库连接、迁移与基础配置种子加载。"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "eduintel.db"
MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = get_connection(db_path)
    for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
        conn.executescript(sql_file.read_text(encoding="utf-8"))
    conn.commit()
    return conn


def seed_reference_data(
    conn: sqlite3.Connection,
    config_dir: Path | None = None,
) -> None:
    """幂等写入 brands / regions / sources 基础配置。"""
    cfg_dir = config_dir or (PROJECT_ROOT / "config")
    now = utc_now_iso()

    brands_data: dict[str, Any] = yaml.safe_load((cfg_dir / "brands.yaml").read_text(encoding="utf-8"))
    for b in brands_data.get("brands", []):
        conn.execute(
            """
            INSERT INTO brands (brand_id, name_zh, name_en, enabled, created_at_utc)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(brand_id) DO UPDATE SET
                name_zh = excluded.name_zh,
                name_en = excluded.name_en,
                enabled = excluded.enabled
            """,
            (b["brand_id"], b["name_zh"], b["name_en"], int(bool(b.get("enabled", True))), now),
        )

    regions_data: dict[str, Any] = yaml.safe_load((cfg_dir / "regions.yaml").read_text(encoding="utf-8"))
    for city in regions_data.get("cities", []):
        for dist in city.get("districts", []):
            region_id = f"{city['city_id']}_{dist['district_id']}"
            conn.execute(
                """
                INSERT INTO regions (region_id, city_id, city_name_zh, district_name_zh, adcode, enabled)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(region_id) DO UPDATE SET
                    district_name_zh = excluded.district_name_zh,
                    adcode = excluded.adcode,
                    enabled = excluded.enabled
                """,
                (
                    region_id,
                    city["city_id"],
                    city["name_zh"],
                    dist["name_zh"],
                    str(dist["adcode"]),
                    int(bool(city.get("enabled", True))),
                ),
            )

    sources_data: dict[str, Any] = yaml.safe_load((cfg_dir / "sources.yaml").read_text(encoding="utf-8"))
    for s in sources_data.get("sources", []):
        conn.execute(
            """
            INSERT INTO sources (
                source_id, brand_id, source_name, source_url, source_type,
                collector_type, verification_status, reliability_level
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_id) DO UPDATE SET
                source_name = excluded.source_name,
                source_url = excluded.source_url,
                verification_status = excluded.verification_status,
                reliability_level = excluded.reliability_level
            """,
            (
                s["source_id"],
                s["brand_id"],
                s["source_name"],
                s["source_url"],
                s["source_type"],
                s["collector_type"],
                s["verification_status"],
                s["reliability_level"],
            ),
        )

    conn.commit()
