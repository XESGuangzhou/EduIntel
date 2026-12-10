"""标准化人工核实与公开招生简章/海报 CSV 导入解析器。"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from pipeline.class_ingest import ClassCandidate

BRAND_ALIAS_MAP = {
    "新东方": "new_oriental",
    "广州新东方": "new_oriental",
    "new_oriental": "new_oriental",
    "星火": "xinghuo",
    "星火教育": "xinghuo",
    "xinghuo": "xinghuo",
    "英孚": "ef",
    "英孚教育": "ef",
    "英孚青少儿英语": "ef",
    "ef": "ef",
}


def _opt_str(val: str | None) -> str | None:
    if val is None:
        return None
    s = val.strip()
    return s if s else None


def _opt_int(val: str | None) -> int | None:
    s = _opt_str(val)
    if s is None:
        return None
    return int(float(s))


def _opt_float(val: str | None) -> float | None:
    s = _opt_str(val)
    if s is None:
        return None
    return float(s)


def load_classes_from_csv(csv_path: Path, source_id: str = "manual_import_csv") -> list[ClassCandidate]:
    """
    读取人工整理的招生简章/课表 CSV，转换为 ClassCandidate 列表。
    所有留空单元格严格保持 None，绝不默认填 0。
    """
    candidates: list[ClassCandidate] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=2):
            raw_brand = _opt_str(row.get("brand_id") or row.get("brand"))
            if not raw_brand:
                continue
            brand_id = BRAND_ALIAS_MAP.get(raw_brand.lower(), BRAND_ALIAS_MAP.get(raw_brand, raw_brand))
            course_name = _opt_str(row.get("course_name"))
            class_name = _opt_str(row.get("class_name")) or course_name
            if not course_name or not class_name:
                continue

            raw_payload: dict[str, Any] = {k: v for k, v in row.items() if k is not None and _opt_str(v) is not None}
            raw_payload["_csv_file"] = csv_path.name
            raw_payload["_csv_row"] = idx

            cand = ClassCandidate(
                brand_id=brand_id,
                source_id=source_id,
                source_class_id=_opt_str(row.get("source_class_id")) or _opt_str(row.get("class_code")),
                class_code=_opt_str(row.get("class_code")),
                campus_id=_opt_str(row.get("campus_id")),
                campus_name_hint=_opt_str(row.get("campus_name")),
                course_name=course_name,
                class_name=class_name,
                course_category=_opt_str(row.get("course_category")),
                age_min=_opt_int(row.get("age_min")),
                age_max=_opt_int(row.get("age_max")),
                course_level=_opt_str(row.get("course_level")),
                delivery_mode=_opt_str(row.get("delivery_mode")) or "unknown",  # type: ignore[arg-type]
                start_date=_opt_str(row.get("start_date")),
                end_date=_opt_str(row.get("end_date")),
                enrollment_season=_opt_str(row.get("enrollment_season")),  # type: ignore[arg-type]
                weekday=_opt_str(row.get("weekday")),
                start_time=_opt_str(row.get("start_time")),
                end_time=_opt_str(row.get("end_time")),
                total_lessons=_opt_int(row.get("total_lessons")),
                lesson_duration_min=_opt_int(row.get("lesson_duration_min")),
                weekly_frequency=_opt_float(row.get("weekly_frequency")),
                price_cny=_opt_float(row.get("price_cny")),
                capacity=_opt_int(row.get("capacity")),
                remaining_seats=_opt_int(row.get("remaining_seats")),
                enrollment_status=_opt_str(row.get("enrollment_status")) or "unknown",  # type: ignore[arg-type]
                actual_start_status=_opt_str(row.get("actual_start_status")) or "planned",  # type: ignore[arg-type]
                confidence_level=_opt_str(row.get("confidence_level")) or "B",  # type: ignore[arg-type]
                verification_status=_opt_str(row.get("verification_status")) or "verified",  # type: ignore[arg-type]
                source_url=_opt_str(row.get("source_url")) or f"local://{csv_path.name}#L{idx}",
                evidence_summary=_opt_str(row.get("evidence_summary")) or f"人工导入({csv_path.name}第{idx}行)",
                raw_payload=raw_payload,
            )
            candidates.append(cand)
    return candidates
