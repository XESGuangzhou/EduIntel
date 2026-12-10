"""
独立开班量经营容量估算模型（可信度固定 D 级，与真实数据严格分离）。

核心公式（稳态近似）：
  每周目标英语班课课次 = 有效校区数 × 单校区平均教室数 × 每周有效教学天数 × 每日每间教室可排课次数 × 教室利用率 × 目标英语班课占用比例
  同期在读班级估算     = 每周目标英语班课课次 ÷ 每班每周上课频次
  季度新增开班估算     = 同期在读班级估算 × 季度有效教学周数 ÷ 平均课程周期周数
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from database.db import utc_now_iso

# 初始行业参考假设（明确标注为 unverified，支持用户在数据库或前端中人工校准）
DEFAULT_SCENARIOS: dict[str, dict[str, dict[str, float]]] = {
    "new_oriental": {
        "conservative": {
            "avg_classrooms_per_campus": 8.0,
            "effective_teaching_days_per_week": 3.0,
            "slots_per_classroom_per_day": 3.0,
            "classroom_utilization_rate": 0.45,
            "target_english_class_share": 0.35,
            "weekly_frequency_per_class": 1.0,
            "effective_teaching_weeks_per_quarter": 12.0,
            "avg_course_cycle_weeks": 16.0,
        },
        "baseline": {
            "avg_classrooms_per_campus": 10.0,
            "effective_teaching_days_per_week": 3.5,
            "slots_per_classroom_per_day": 3.5,
            "classroom_utilization_rate": 0.55,
            "target_english_class_share": 0.45,
            "weekly_frequency_per_class": 1.0,
            "effective_teaching_weeks_per_quarter": 12.0,
            "avg_course_cycle_weeks": 16.0,
        },
        "optimistic": {
            "avg_classrooms_per_campus": 12.0,
            "effective_teaching_days_per_week": 4.0,
            "slots_per_classroom_per_day": 4.0,
            "classroom_utilization_rate": 0.65,
            "target_english_class_share": 0.55,
            "weekly_frequency_per_class": 1.0,
            "effective_teaching_weeks_per_quarter": 12.0,
            "avg_course_cycle_weeks": 15.0,
        },
    },
    "xinghuo": {
        "conservative": {
            "avg_classrooms_per_campus": 6.0,
            "effective_teaching_days_per_week": 3.0,
            "slots_per_classroom_per_day": 3.0,
            "classroom_utilization_rate": 0.40,
            "target_english_class_share": 0.20,
            "weekly_frequency_per_class": 1.0,
            "effective_teaching_weeks_per_quarter": 12.0,
            "avg_course_cycle_weeks": 16.0,
        },
        "baseline": {
            "avg_classrooms_per_campus": 8.0,
            "effective_teaching_days_per_week": 3.5,
            "slots_per_classroom_per_day": 3.0,
            "classroom_utilization_rate": 0.50,
            "target_english_class_share": 0.28,
            "weekly_frequency_per_class": 1.0,
            "effective_teaching_weeks_per_quarter": 12.0,
            "avg_course_cycle_weeks": 16.0,
        },
        "optimistic": {
            "avg_classrooms_per_campus": 10.0,
            "effective_teaching_days_per_week": 4.0,
            "slots_per_classroom_per_day": 3.5,
            "classroom_utilization_rate": 0.60,
            "target_english_class_share": 0.35,
            "weekly_frequency_per_class": 1.0,
            "effective_teaching_weeks_per_quarter": 12.0,
            "avg_course_cycle_weeks": 15.0,
        },
    },
    "ef": {
        "conservative": {
            "avg_classrooms_per_campus": 8.0,
            "effective_teaching_days_per_week": 4.0,
            "slots_per_classroom_per_day": 3.0,
            "classroom_utilization_rate": 0.45,
            "target_english_class_share": 0.85,
            "weekly_frequency_per_class": 2.0,
            "effective_teaching_weeks_per_quarter": 12.0,
            "avg_course_cycle_weeks": 24.0,
        },
        "baseline": {
            "avg_classrooms_per_campus": 10.0,
            "effective_teaching_days_per_week": 4.5,
            "slots_per_classroom_per_day": 3.5,
            "classroom_utilization_rate": 0.55,
            "target_english_class_share": 0.90,
            "weekly_frequency_per_class": 2.0,
            "effective_teaching_weeks_per_quarter": 12.0,
            "avg_course_cycle_weeks": 20.0,
        },
        "optimistic": {
            "avg_classrooms_per_campus": 12.0,
            "effective_teaching_days_per_week": 5.0,
            "slots_per_classroom_per_day": 4.0,
            "classroom_utilization_rate": 0.65,
            "target_english_class_share": 0.95,
            "weekly_frequency_per_class": 2.0,
            "effective_teaching_weeks_per_quarter": 12.0,
            "avg_course_cycle_weeks": 18.0,
        },
    },
}


@dataclass(frozen=True)
class EstimationParams:
    avg_classrooms_per_campus: float
    effective_teaching_days_per_week: float
    slots_per_classroom_per_day: float
    classroom_utilization_rate: float
    target_english_class_share: float
    weekly_frequency_per_class: float
    effective_teaching_weeks_per_quarter: float
    avg_course_cycle_weeks: float


def compute_capacity_estimation(effective_campuses: int, params: EstimationParams) -> dict[str, float]:
    """执行确定性稳态容量估算公式。"""
    if effective_campuses <= 0 or params.weekly_frequency_per_class <= 0 or params.avg_course_cycle_weeks <= 0:
        return {
            "weekly_target_english_sessions": 0.0,
            "estimated_active_classes": 0.0,
            "estimated_quarterly_new_classes": 0.0,
        }

    weekly_sessions = (
        effective_campuses
        * params.avg_classrooms_per_campus
        * params.effective_teaching_days_per_week
        * params.slots_per_classroom_per_day
        * params.classroom_utilization_rate
        * params.target_english_class_share
    )
    active_classes = weekly_sessions / params.weekly_frequency_per_class
    quarterly_new = active_classes * params.effective_teaching_weeks_per_quarter / params.avg_course_cycle_weeks
    return {
        "weekly_target_english_sessions": round(weekly_sessions, 1),
        "estimated_active_classes": round(active_classes, 1),
        "estimated_quarterly_new_classes": round(quarterly_new, 1),
    }


def seed_default_estimation_parameters(conn: sqlite3.Connection) -> None:
    """幂等写入初始参考参数（不覆盖用户已手工调整的校准参数）。"""
    now = utc_now_iso()
    for brand_id, scenarios in DEFAULT_SCENARIOS.items():
        for scenario, p in scenarios.items():
            param_id = f"est_{brand_id}_{scenario}"
            conn.execute(
                """
                INSERT OR IGNORE INTO estimation_parameters (
                    param_id, brand_id, scenario,
                    avg_classrooms_per_campus, effective_teaching_days_per_week,
                    slots_per_classroom_per_day, classroom_utilization_rate,
                    target_english_class_share, weekly_frequency_per_class,
                    effective_teaching_weeks_per_quarter, avg_course_cycle_weeks,
                    param_source, verified_at_utc, notes, updated_at_utc
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    param_id,
                    brand_id,
                    scenario,
                    p["avg_classrooms_per_campus"],
                    p["effective_teaching_days_per_week"],
                    p["slots_per_classroom_per_day"],
                    p["classroom_utilization_rate"],
                    p["target_english_class_share"],
                    p["weekly_frequency_per_class"],
                    p["effective_teaching_weeks_per_quarter"],
                    p["avg_course_cycle_weeks"],
                    "initial_industry_assumption_unverified",
                    None,
                    "初始行业参考假设（未实地校准），建议根据实地/电话调研人工调整参数。",
                    now,
                ),
            )
    conn.commit()


def get_brand_capacity_estimations(
    conn: sqlite3.Connection,
    campus_basis: str = "candidate",
) -> dict[str, Any]:
    """
    基于数据库真实校区数量计算三情景容量估算区间。
    campus_basis: 'candidate' (排除确认停业) | 'verified' (仅已核实有效校区)
    """
    seed_default_estimation_parameters(conn)

    brands = conn.execute(
        "SELECT brand_id, name_zh AS brand_name FROM brands WHERE enabled = 1 ORDER BY brand_id"
    ).fetchall()

    results: list[dict[str, Any]] = []
    for b in brands:
        bid = b["brand_id"]
        if campus_basis == "verified":
            c_cnt = conn.execute(
                "SELECT COUNT(*) FROM campuses WHERE brand_id = ? AND operating_status = 'active'",
                (bid,),
            ).fetchone()[0]
        else:
            c_cnt = conn.execute(
                "SELECT COUNT(*) FROM campuses WHERE brand_id = ? AND operating_status != 'inactive'",
                (bid,),
            ).fetchone()[0]

        param_rows = conn.execute(
            "SELECT * FROM estimation_parameters WHERE brand_id = ?",
            (bid,),
        ).fetchall()

        scenarios_out: dict[str, dict[str, Any]] = {}
        for pr in param_rows:
            ep = EstimationParams(
                avg_classrooms_per_campus=pr["avg_classrooms_per_campus"],
                effective_teaching_days_per_week=pr["effective_teaching_days_per_week"],
                slots_per_classroom_per_day=pr["slots_per_classroom_per_day"],
                classroom_utilization_rate=pr["classroom_utilization_rate"],
                target_english_class_share=pr["target_english_class_share"],
                weekly_frequency_per_class=pr["weekly_frequency_per_class"],
                effective_teaching_weeks_per_quarter=pr["effective_teaching_weeks_per_quarter"],
                avg_course_cycle_weeks=pr["avg_course_cycle_weeks"],
            )
            calc = compute_capacity_estimation(c_cnt, ep)
            scenarios_out[pr["scenario"]] = {
                "params": {
                    "avg_classrooms_per_campus": pr["avg_classrooms_per_campus"],
                    "effective_teaching_days_per_week": pr["effective_teaching_days_per_week"],
                    "slots_per_classroom_per_day": pr["slots_per_classroom_per_day"],
                    "classroom_utilization_rate": pr["classroom_utilization_rate"],
                    "target_english_class_share": pr["target_english_class_share"],
                    "weekly_frequency_per_class": pr["weekly_frequency_per_class"],
                    "effective_teaching_weeks_per_quarter": pr["effective_teaching_weeks_per_quarter"],
                    "avg_course_cycle_weeks": pr["avg_course_cycle_weeks"],
                },
                "param_source": pr["param_source"],
                "verified_at_utc": pr["verified_at_utc"],
                **calc,
            }

        active_vals = [v["estimated_active_classes"] for v in scenarios_out.values()]
        q_new_vals = [v["estimated_quarterly_new_classes"] for v in scenarios_out.values()]

        results.append(
            {
                "brand_id": bid,
                "brand_name": b["brand_name"],
                "data_type": "estimated",
                "confidence_level": "D",
                "campus_basis": campus_basis,
                "effective_campuses_used": c_cnt,
                "active_classes_range": [round(min(active_vals)), round(max(active_vals))] if active_vals else None,
                "quarterly_new_classes_range": [round(min(q_new_vals)), round(max(q_new_vals))] if q_new_vals else None,
                "scenarios": scenarios_out,
            }
        )

    return {
        "data_type": "estimated",
        "confidence_level": "D",
        "campus_basis": campus_basis,
        "disclaimer": (
            "本模块为独立稳态经营容量估算（D级可信度），输出保守—乐观区间，不代表实际经营数据，"
            "且绝不自动填补真实班级数据缺口；寒暑假/春秋季、校区规模及1对1占用差异需人工校准。"
        ),
        "by_brand": results,
    }
