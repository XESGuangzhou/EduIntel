"""地址标准化、行政区识别、电话清洗与英语业务状态推断。"""

from __future__ import annotations

import re
import unicodedata

GZ_DISTRICTS: list[tuple[str, str, tuple[str, ...]]] = [
    ("liwan", "荔湾区", ("荔湾区", "荔湾")),
    ("yuexiu", "越秀区", ("越秀区", "越秀")),
    ("haizhu", "海珠区", ("海珠区", "海珠")),
    ("tianhe", "天河区", ("天河区", "天河")),
    ("baiyun", "白云区", ("白云区", "白云")),
    ("huangpu", "黄埔区", ("黄埔区", "黄埔", "萝岗")),
    ("panyu", "番禺区", ("番禺区", "番禺")),
    ("huadu", "花都区", ("花都区", "花都")),
    ("nansha", "南沙区", ("南沙区", "南沙")),
    ("conghua", "从化区", ("从化区", "从化")),
    ("zengcheng", "增城区", ("增城区", "增城")),
]

SHARED_HOTLINE_PREFIXES = ("400", "800", "95")


def normalize_address(raw_addr: str) -> str:
    """标准化地址文本用于确定性比对，保留楼层/单元信息避免误合并同楼不同中心。"""
    text = unicodedata.normalize("NFKC", (raw_addr or "").strip())
    text = re.sub(r"\s+", "", text)
    text = re.sub(r"^中国", "", text)
    text = re.sub(r"^广东省", "", text)
    # 去除括号内补充地标说明
    text = re.sub(r"\([^)]{1,25}\)", "", text)
    text = re.sub(r"[，,。.;；:：\-_]", "", text)
    return text.lower()


def detect_district_from_text(text: str) -> tuple[str | None, str | None]:
    """从文本中识别广州 11 个行政区。"""
    s = text or ""
    for dist_id, dist_name, aliases in GZ_DISTRICTS:
        if any(a in s for a in aliases):
            return dist_id, dist_name
    return None, None


def normalize_phone(raw_phone: str | None) -> str | None:
    """清洗公开电话；取首个号码并去除分隔符。"""
    if not raw_phone:
        return None
    first = re.split(r"[;；,/|、]", raw_phone.strip())[0].strip()
    digits = re.sub(r"[^\d]", "", first)
    if len(digits) < 7:
        return None
    return digits


def is_campus_specific_phone(phone: str | None) -> bool:
    """判断是否为校区专属电话（排除全国统一 400/800/95 客服总机，防止误合并不同校区）。"""
    if not phone:
        return False
    return not phone.startswith(SHARED_HOTLINE_PREFIXES)


def infer_english_business_status(brand_id: str, campus_name: str) -> str:
    """保守推断青少儿英语业务状态：无确凿证据时保持 unknown。"""
    name_l = (campus_name or "").lower()
    if brand_id == "ef":
        # 英孚主营英语培训（成人/游学已在关键词阶段排除）
        return "confirmed"
    if any(kw in name_l for kw in ("英语", "english", "双语", "剑桥", "ket", "pet")):
        return "confirmed"
    return "unknown"
