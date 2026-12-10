"""自然季度/年度统计分析、数据覆盖率与可比性校验引擎。"""

from __future__ import annotations

import sqlite3
from typing import Any


def _safe_pct_change(curr: int | None, prev: int | None, comparable: bool) -> float | None:
    """同比/环比仅在口径可比且分母大于 0 时计算；否则返回 None（不可比较）。"""
    if not comparable or curr is None or prev is None or prev <= 0:
        return None
    return round((curr - prev) / prev * 100.0, 2)


def get_campus_overview(conn: sqlite3.Connection) -> dict[str, Any]:
    """统计各品牌与广州 11 区的校区核心指标。"""
    brand_rows = conn.execute(
        """
        SELECT
            b.brand_id,
            b.name_zh AS brand_name,
            COUNT(c.campus_id) AS candidate_campuses,
            SUM(CASE WHEN c.operating_status = 'active' THEN 1 ELSE 0 END) AS active_campuses,
            SUM(CASE WHEN c.verification_status = 'verified' THEN 1 ELSE 0 END) AS verified_campuses,
            SUM(CASE WHEN c.english_business_status = 'confirmed' THEN 1 ELSE 0 END) AS english_confirmed_campuses,
            SUM(CASE WHEN c.operating_status = 'inactive' THEN 1 ELSE 0 END) AS closed_campuses,
            SUM(CASE WHEN c.operating_status = 'relocated' THEN 1 ELSE 0 END) AS relocated_campuses,
            SUM(CASE WHEN c.operating_status = 'suspected_closed' THEN 1 ELSE 0 END) AS suspected_closed_campuses,
            SUM(CASE WHEN c.operating_status = 'unverified' THEN 1 ELSE 0 END) AS unverified_campuses
        FROM brands b
        LEFT JOIN campuses c ON c.brand_id = b.brand_id
        WHERE b.enabled = 1
        GROUP BY b.brand_id
        ORDER BY candidate_campuses DESC, b.brand_id
        """
    ).fetchall()

    by_brand = [dict(r) for r in brand_rows]

    district_rows = conn.execute(
        """
        SELECT
            r.region_id,
            r.district_name_zh,
            r.adcode,
            COUNT(c.campus_id) AS total_campuses,
            SUM(CASE WHEN c.brand_id = 'new_oriental' THEN 1 ELSE 0 END) AS new_oriental,
            SUM(CASE WHEN c.brand_id = 'xinghuo' THEN 1 ELSE 0 END) AS xinghuo,
            SUM(CASE WHEN c.brand_id = 'ef' THEN 1 ELSE 0 END) AS ef
        FROM regions r
        LEFT JOIN campuses c ON c.district_name_zh = r.district_name_zh
        WHERE r.enabled = 1
        GROUP BY r.region_id
        ORDER BY total_campuses DESC, r.adcode
        """
    ).fetchall()

    by_district = [dict(r) for r in district_rows]

    confidence_rows = conn.execute(
        """
        SELECT confidence_level, COUNT(*) AS cnt
        FROM campuses
        GROUP BY confidence_level
        ORDER BY confidence_level
        """
    ).fetchall()

    total_candidates = sum(b["candidate_campuses"] for b in by_brand)
    total_verified = sum(b["verified_campuses"] for b in by_brand)
    total_eng = sum(b["english_confirmed_campuses"] for b in by_brand)

    return {
        "totals": {
            "candidate_campuses": total_candidates,
            "verified_campuses": total_verified,
            "english_confirmed_campuses": total_eng,
            "districts_covered": sum(1 for d in by_district if d["total_campuses"] > 0),
            "districts_total": len(by_district),
        },
        "by_brand": by_brand,
        "by_district": by_district,
        "confidence_distribution": {r["confidence_level"]: r["cnt"] for r in confidence_rows},
    }


def get_quarterly_class_metrics(conn: sqlite3.Connection) -> dict[str, Any]:
    """
    计算自然季度（Q1-Q4）线下青少儿英语班课核心指标。
    - 严格分离：仅将 is_target_youth_english=1 且 delivery_mode='offline_class' 纳入核心线下班课开班量；
      online / one_on_one / hybrid 单独统计。
    - 严格区分 0 与 null：若某品牌尚无任何真实班级采集/导入记录，其开班指标标记为 data_state='missing'、值为 None。
    - 严禁在覆盖口径不可比时计算三家占比或同环比。
    """
    brands = [
        dict(r)
        for r in conn.execute(
            "SELECT brand_id, name_zh AS brand_name FROM brands WHERE enabled = 1 ORDER BY brand_id"
        ).fetchall()
    ]

    # 检查每个品牌是否有真实班级数据
    brand_class_counts = {
        r["brand_id"]: r["cnt"]
        for r in conn.execute("SELECT brand_id, COUNT(*) AS cnt FROM classes GROUP BY brand_id").fetchall()
    }
    campus_counts = {
        r["brand_id"]: r["cnt"]
        for r in conn.execute("SELECT brand_id, COUNT(*) AS cnt FROM campuses GROUP BY brand_id").fetchall()
    }

    # 非线下班课单独统计（线上 / 1对1 / 混合）
    non_offline_rows = conn.execute(
        """
        SELECT brand_id, delivery_mode, COUNT(*) AS cnt
        FROM classes
        WHERE is_target_youth_english = 1 AND delivery_mode != 'offline_class'
        GROUP BY brand_id, delivery_mode
        """
    ).fetchall()
    non_offline_summary = [dict(r) for r in non_offline_rows]

    # 按品牌 × 首次开课季度聚合核心线下班课
    q_rows = conn.execute(
        """
        SELECT
            brand_id,
            first_start_quarter AS quarter,
            COUNT(*) AS planned_classes,
            SUM(CASE WHEN actual_start_status IN ('confirmed_started', 'in_progress', 'completed') THEN 1 ELSE 0 END) AS confirmed_classes,
            SUM(CASE WHEN actual_start_status IN ('confirmed_started', 'in_progress') THEN 1 ELSE 0 END) AS active_classes,
            SUM(CASE WHEN actual_start_status != 'cancelled' THEN 1 ELSE 0 END) AS new_classes_excl_cancelled,
            SUM(CASE WHEN actual_start_status = 'cancelled' THEN 1 ELSE 0 END) AS cancelled_classes,
            SUM(CASE WHEN enrollment_status = 'full' THEN 1 ELSE 0 END) AS full_classes,
            AVG(price_cny) AS avg_price_cny,
            AVG(unit_price_cny) AS avg_unit_price_cny
        FROM classes
        WHERE is_target_youth_english = 1
          AND delivery_mode = 'offline_class'
          AND first_start_quarter IS NOT NULL
        GROUP BY brand_id, first_start_quarter
        ORDER BY first_start_quarter, brand_id
        """
    ).fetchall()

    quarters = sorted({r["quarter"] for r in q_rows})
    by_brand_quarter: dict[tuple[str, str], dict[str, Any]] = {(r["brand_id"], r["quarter"]): dict(r) for r in q_rows}

    all_brands_have_class_data = all(brand_class_counts.get(b["brand_id"], 0) > 0 for b in brands)
    coverage_status = [
        {
            "brand_id": b["brand_id"],
            "brand_name": b["brand_name"],
            "observed_total_classes": brand_class_counts.get(b["brand_id"], 0) or None,
            "data_state": "observed" if brand_class_counts.get(b["brand_id"], 0) > 0 else "missing",
        }
        for b in brands
    ]

    quarterly_records: list[dict[str, Any]] = []
    for idx, q in enumerate(quarters):
        prev_q = quarters[idx - 1] if idx > 0 else None
        year = int(q[:4])
        prev_yoy_q = f"{year - 1}{q[4:]}"

        q_total_planned = sum(
            by_brand_quarter[(b["brand_id"], q)]["planned_classes"]
            for b in brands
            if (b["brand_id"], q) in by_brand_quarter
        )

        for b in brands:
            bid = b["brand_id"]
            has_brand_data = brand_class_counts.get(bid, 0) > 0
            rec = by_brand_quarter.get((bid, q))

            if not has_brand_data:
                quarterly_records.append(
                    {
                        "quarter": q,
                        "brand_id": bid,
                        "brand_name": b["brand_name"],
                        "data_state": "missing",
                        "planned_classes": None,
                        "confirmed_classes": None,
                        "active_classes": None,
                        "new_classes": None,
                        "cancelled_classes": None,
                        "full_classes": None,
                        "avg_classes_per_campus": None,
                        "qoq_pct": None,
                        "yoy_pct": None,
                        "observable_share_pct": None,
                        "avg_price_cny": None,
                        "avg_unit_price_cny": None,
                        "comparability_note": "该品牌暂无真实班级采集/导入数据（缺失而非零）",
                    }
                )
                continue

            planned = rec["planned_classes"] if rec else 0
            confirmed = rec["confirmed_classes"] if rec else 0
            active = rec["active_classes"] if rec else 0
            new_cls = rec["new_classes_excl_cancelled"] if rec else 0
            cancelled = rec["cancelled_classes"] if rec else 0
            full_cls = rec["full_classes"] if rec else 0

            c_cnt = campus_counts.get(bid, 0)
            avg_per_campus = round(planned / c_cnt, 2) if c_cnt > 0 else None

            prev_rec = by_brand_quarter.get((bid, prev_q)) if prev_q else None
            yoy_rec = by_brand_quarter.get((bid, prev_yoy_q))
            qoq = _safe_pct_change(planned, prev_rec["planned_classes"] if prev_rec else None, comparable=True)
            yoy = _safe_pct_change(planned, yoy_rec["planned_classes"] if yoy_rec else None, comparable=True)

            # 仅当三家机构均有可比口径数据时，才允许计算三家之间可观测开班量占比
            share = (
                round(planned / q_total_planned * 100.0, 2)
                if all_brands_have_class_data and q_total_planned > 0
                else None
            )
            note = (
                "仅反映三家样本可观测计划开班占比，不代表广州整体市场份额"
                if share is not None
                else "三家机构班级数据覆盖口径尚不可比，暂不计算占比"
            )

            quarterly_records.append(
                {
                    "quarter": q,
                    "brand_id": bid,
                    "brand_name": b["brand_name"],
                    "data_state": "observed",
                    "planned_classes": planned,
                    "confirmed_classes": confirmed,
                    "active_classes": active,
                    "new_classes": new_cls,
                    "cancelled_classes": cancelled,
                    "full_classes": full_cls,
                    "avg_classes_per_campus": avg_per_campus,
                    "qoq_pct": qoq,
                    "yoy_pct": yoy,
                    "observable_share_pct": share,
                    "avg_price_cny": round(rec["avg_price_cny"], 2) if rec and rec["avg_price_cny"] is not None else None,
                    "avg_unit_price_cny": (
                        round(rec["avg_unit_price_cny"], 2) if rec and rec["avg_unit_price_cny"] is not None else None
                    ),
                    "comparability_note": note,
                }
            )

    return {
        "has_any_real_class_data": len(quarters) > 0,
        "all_brands_comparable": all_brands_have_class_data and len(quarters) > 0,
        "coverage_by_brand": coverage_status,
        "quarters": quarters,
        "quarterly_offline_classes": quarterly_records,
        "non_offline_classes": non_offline_summary,
        "disclaimer": "2026年历史或尚未采集的班级数据严格标记为 missing/null，绝不自动填 0 或以估算值替代。",
    }
