"""校区确定性去重与冲突检测（遵循需求 8.3：不凭名称相似度或坐标距离强制合并）。"""

from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

from collectors.base import CampusCandidate
from pipeline.normalize import is_campus_specific_phone


@dataclass
class MatchDecision:
    action: str  # "merge" | "insert" | "insert_and_review"
    matched_campus_id: str | None = None
    match_rule: str | None = None
    review_reason: str | None = None
    conflict_campus_id: str | None = None


def haversine_meters(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def text_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def resolve_campus_match(conn: sqlite3.Connection, candidate: CampusCandidate) -> MatchDecision:
    """
    确定性匹配顺序：
    1. 同一 amap_poi_id
    2. 同一 (source_id, source_campus_id) 别名映射
    3. 同品牌 + 同标准化地址
    4. 同品牌 + 同校区专属公开电话（排除 400/800 总机）
    5. 同品牌近距离/高相似度疑似重复 -> 不强制合并，独立建档并进入 review_queue
    """
    # 1. 高德 POI ID 精确匹配
    if candidate.amap_poi_id:
        row = conn.execute(
            "SELECT campus_id FROM campuses WHERE amap_poi_id = ?",
            (candidate.amap_poi_id,),
        ).fetchone()
        if row:
            return MatchDecision(action="merge", matched_campus_id=row["campus_id"], match_rule="amap_poi_id")

    # 2. 来源别名精确匹配
    alias_row = conn.execute(
        "SELECT campus_id FROM campus_aliases WHERE source_id = ? AND source_campus_id = ?",
        (candidate.source_id, candidate.source_campus_id),
    ).fetchone()
    if alias_row:
        return MatchDecision(action="merge", matched_campus_id=alias_row["campus_id"], match_rule="source_alias")

    # 3. 同品牌 + 同标准化地址
    if candidate.normalized_address:
        addr_row = conn.execute(
            "SELECT campus_id FROM campuses WHERE brand_id = ? AND normalized_address = ?",
            (candidate.brand_id, candidate.normalized_address),
        ).fetchone()
        if addr_row:
            return MatchDecision(action="merge", matched_campus_id=addr_row["campus_id"], match_rule="brand_norm_address")

    # 4. 同品牌 + 同校区专属电话（必须同时满足同行政区且地址相近或距离 ≤ 150m，防止全市总机/咨询号误合并不同校区）
    if is_campus_specific_phone(candidate.phone):
        phone_rows = conn.execute(
            """
            SELECT campus_id, district_id, normalized_address, longitude, latitude
            FROM campuses WHERE brand_id = ? AND phone = ?
            """,
            (candidate.brand_id, candidate.phone),
        ).fetchall()
        for p_row in phone_rows:
            same_district = (
                candidate.district_id is None
                or p_row["district_id"] is None
                or candidate.district_id == p_row["district_id"]
            )
            addr_sim = text_similarity(candidate.normalized_address, p_row["normalized_address"])
            dist_m = None
            if (
                candidate.longitude is not None
                and candidate.latitude is not None
                and p_row["longitude"] is not None
                and p_row["latitude"] is not None
            ):
                dist_m = haversine_meters(candidate.longitude, candidate.latitude, p_row["longitude"], p_row["latitude"])
            if same_district and (addr_sim >= 0.65 or (dist_m is not None and dist_m <= 150.0)):
                return MatchDecision(action="merge", matched_campus_id=p_row["campus_id"], match_rule="brand_phone")

    # 5. 疑似重复检测（仅标记待核实，绝不强制合并）
    existing_rows: list[Any] = conn.execute(
        """
        SELECT campus_id, canonical_name, normalized_address, district_id, longitude, latitude
        FROM campuses
        WHERE brand_id = ?
        """,
        (candidate.brand_id,),
    ).fetchall()

    for row in existing_rows:
        name_sim = text_similarity(candidate.name, row["canonical_name"])
        addr_sim = text_similarity(candidate.normalized_address, row["normalized_address"])
        dist_m = None
        if (
            candidate.longitude is not None
            and candidate.latitude is not None
            and row["longitude"] is not None
            and row["latitude"] is not None
        ):
            dist_m = haversine_meters(candidate.longitude, candidate.latitude, row["longitude"], row["latitude"])

        if addr_sim >= 0.82 or (name_sim >= 0.85 and candidate.district_id == row["district_id"]) or (
            dist_m is not None and dist_m <= 80.0
        ):
            reason = (
                f"疑似重复校区（未强制合并）: 与 {row['campus_id']} ({row['canonical_name']}) "
                f"名称相似度={name_sim:.2f}, 地址相似度={addr_sim:.2f}"
                + (f", 距离={dist_m:.1f}m" if dist_m is not None else "")
            )
            return MatchDecision(
                action="insert_and_review",
                review_reason=reason,
                conflict_campus_id=row["campus_id"],
            )

    return MatchDecision(action="insert")
