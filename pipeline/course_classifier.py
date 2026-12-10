"""确定性课程分类、年龄段解析、授课形式判别、日期与自然季度归属。"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def load_category_rules(config_path: Path | None = None) -> dict[str, Any]:
    path = config_path or (PROJECT_ROOT / "config" / "categories.yaml")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def normalize_course_name(name: str) -> str:
    text = unicodedata.normalize("NFKC", (name or "").strip())
    text = re.sub(r"\s+", "", text)
    return text.lower()


def classify_course(
    course_name: str,
    explicit_category: str | None = None,
    explicit_delivery_mode: str | None = None,
) -> tuple[bool, str, str]:
    """
    返回: (is_target_youth_english, course_category, delivery_mode)
    - 严格排除成人英语、大学英语、四六级、考研英语等非目标业务。
    - 线上 / 1对1 / 混合式课程单独分类，不混入线下班课 (offline_class)。
    """
    rules = load_category_rules()
    text_l = unicodedata.normalize("NFKC", (course_name or "").strip()).lower()

    # 1. 排除非目标年龄段/成人/大学英语
    excluded = any(kw.lower() in text_l for kw in rules.get("exclude_non_target_keywords", []))

    # 2. 判定授课形式
    valid_modes = {"offline_class", "online", "one_on_one", "hybrid", "unknown"}
    if explicit_delivery_mode and explicit_delivery_mode in valid_modes and explicit_delivery_mode != "unknown":
        delivery_mode = explicit_delivery_mode
    else:
        delivery_mode = "unknown"
        mode_rules: dict[str, list[str]] = rules.get("delivery_mode_rules", {})
        for mode in ("one_on_one", "hybrid", "online", "offline_class"):
            if any(kw.lower() in text_l for kw in mode_rules.get(mode, [])):
                delivery_mode = mode
                break

    if excluded:
        return False, "excluded_non_target", delivery_mode

    # 3. 判定课程分类
    if explicit_category and explicit_category.strip():
        return True, explicit_category.strip(), delivery_mode

    for cat in rules.get("categories", []):
        if any(kw.lower() in text_l for kw in cat.get("keywords", [])):
            return True, cat["category_id"], delivery_mode

    if any(kw.lower() in text_l for kw in rules.get("target_english_hint_keywords", [])):
        return True, "other_youth_english", delivery_mode

    return False, "non_english_or_unknown", delivery_mode


def parse_date_iso(raw_date: str | None) -> str | None:
    """将常见中文/斜杠日期解析为 YYYY-MM-DD；无法可靠解析时返回 None。"""
    if not raw_date:
        return None
    s = unicodedata.normalize("NFKC", raw_date.strip())
    if not s:
        return None
    m = re.search(r"(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})", s)
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        dt = datetime(y, mo, d)
        return dt.strftime("%Y-%m-%d")
    except ValueError:
        return None


def date_to_natural_quarter(iso_date: str | None) -> str | None:
    """按自然季度归属：Q1(1-3), Q2(4-6), Q3(7-9), Q4(10-12)。"""
    if not iso_date:
        return None
    parsed = parse_date_iso(iso_date)
    if not parsed:
        return None
    year = int(parsed[:4])
    month = int(parsed[5:7])
    q = (month - 1) // 3 + 1
    return f"{year}Q{q}"


def infer_enrollment_season(class_name: str, start_date_iso: str | None = None) -> str:
    """识别招生季：寒假/春季/暑假/秋季。"""
    s = class_name or ""
    if any(k in s for k in ("寒假", "冬令营", "冬季")):
        return "winter"
    if any(k in s for k in ("暑假", "暑期", "夏令营", "夏季")):
        return "summer"
    if any(k in s for k in ("春季", "春班", "春期")):
        return "spring"
    if any(k in s for k in ("秋季", "秋班", "秋期")):
        return "autumn"
    if start_date_iso:
        month = int(start_date_iso[5:7])
        if month in (1, 2):
            return "winter"
        if month in (3, 4, 5):
            return "spring"
        if month in (7, 8):
            return "summer"
        if month in (9, 10, 11):
            return "autumn"
    return "unknown"


def parse_age_range(text: str | None) -> tuple[int | None, int | None]:
    """从文本提取年龄区间，如 '3-6岁' -> (3, 6)；无法提取返回 (None, None)。"""
    if not text:
        return None, None
    s = unicodedata.normalize("NFKC", text)
    m = re.search(r"(\d{1,2})\s*[-~至到—]\s*(\d{1,2})\s*岁", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if 1 <= a <= b <= 25:
            return a, b
    return None, None
