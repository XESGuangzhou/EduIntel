"""广州新东方官方校区专题页静态 HTML 解析器 (https://gz.xdf.cn/zhuanti/ynmap/index.html)。"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import httpx
from bs4 import BeautifulSoup

from collectors.base import BaseCollector, CampusCandidate, CollectorResult, FileHttpCache, sha256_text
from pipeline.normalize import detect_district_from_text, infer_english_business_status, normalize_address

XDF_GZ_YNMAP_URL = "https://gz.xdf.cn/zhuanti/ynmap/index.html"
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class XdfGzYnmapCollector(BaseCollector):
    source_id = "xdf_gz_ynmap"

    def __init__(
        self,
        cache_dir: Path,
        cache_ttl_hours: int = 24,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.cache = FileHttpCache(cache_dir / "websites", ttl_seconds=cache_ttl_hours * 3600)
        self._client = http_client
        self.requests_made = 0
        self.cache_hits = 0

    def discover(self) -> list[dict[str, Any]]:
        return [{"url": XDF_GZ_YNMAP_URL, "brand_id": "new_oriental"}]

    def fetch(self, task: dict[str, Any]) -> str:
        url = task["url"]
        cached = self.cache.get(url)
        if isinstance(cached, str) and cached:
            self.cache_hits += 1
            return cached

        headers = {"User-Agent": DEFAULT_UA, "Accept-Language": "zh-CN,zh;q=0.9"}
        if self._client is not None:
            resp = self._client.get(url, headers=headers, timeout=25.0)
            resp.raise_for_status()
            html = resp.text
        else:
            with httpx.Client(timeout=25.0, follow_redirects=True) as client:
                resp = client.get(url, headers=headers)
                resp.raise_for_status()
                html = resp.text

        self.requests_made += 1
        self.cache.set(url, html)
        return html

    def parse(self, raw_data: Any, task: dict[str, Any]) -> list[dict[str, Any]]:
        """从静态 HTML 中提取包含“校区/中心”名称与广州地址的区块。"""
        html = str(raw_data or "")
        soup = BeautifulSoup(html, "html.parser")
        items: list[dict[str, Any]] = []
        seen_addrs: set[str] = set()

        # 策略1：查找包含明确地址文本的节点，并就近提取标题
        addr_pattern = re.compile(r"(?:地址[:：]\s*)?(广州市[^\s<>；;]{5,60})")
        for text_node in soup.find_all(string=addr_pattern):
            parent = text_node.parent
            block = parent
            for _ in range(3):
                if block is None or block.parent is None:
                    break
                block_text = block.get_text(" ", strip=True)
                if len(block_text) > 15 and ("校区" in block_text or "教学" in block_text or "中心" in block_text):
                    break
                block = block.parent

            if block is None:
                continue
            block_text = re.sub(r"\s+", " ", block.get_text(" ", strip=True))
            addr_match = addr_pattern.search(block_text)
            if not addr_match:
                continue
            raw_addr = addr_match.group(1).strip("（）()，,。.")
            if len(raw_addr) < 8 or raw_addr in seen_addrs:
                continue

            # 提取校区名称
            name_match = re.search(r"([\u4e00-\u9fa5A-Za-z0-9]{2,20}(?:校区|学习中心|教学区|教学点|成长中心))", block_text)
            if name_match:
                name = name_match.group(1)
                if not name.startswith("新东方"):
                    name = f"广州新东方({name})"
            else:
                name = f"广州新东方({raw_addr[:12]})"

            seen_addrs.add(raw_addr)
            items.append({"name": name, "raw_address": raw_addr, "snippet": block_text[:160]})

        return items

    def normalize(self, parsed_items: list[dict[str, Any]], task: dict[str, Any]) -> list[CampusCandidate]:
        candidates: list[CampusCandidate] = []
        for item in parsed_items:
            raw_addr = item["raw_address"]
            norm_addr = normalize_address(raw_addr)
            district_id, district_name = detect_district_from_text(raw_addr)
            source_campus_id = f"xdf_ynmap_{sha256_text(norm_addr)[:12]}"
            candidates.append(
                CampusCandidate(
                    brand_id="new_oriental",
                    source_id=self.source_id,
                    source_campus_id=source_campus_id,
                    source_url=task["url"],
                    city_id="guangzhou",
                    district_id=district_id,
                    district_name_zh=district_name,
                    name=item["name"],
                    raw_address=raw_addr,
                    normalized_address=norm_addr,
                    phone=None,
                    operating_status="active",
                    english_business_status=infer_english_business_status("new_oriental", item["name"]),
                    confidence_level="B",
                    verification_status="verified",
                    evidence_summary=f"广州新东方官网校区页: {item['name']} | {raw_addr}",
                    raw_payload=item,
                )
            )
        return candidates

    def run(self) -> CollectorResult:
        try:
            task = self.discover()[0]
            html = self.fetch(task)
            parsed = self.parse(html, task)
            records = self.validate(self.normalize(parsed, task))
            return CollectorResult(
                source_id=self.source_id,
                status="success",
                records=records,
                requests_made=self.requests_made,
                cache_hits=self.cache_hits,
            )
        except Exception as exc:  # noqa: BLE001
            return CollectorResult(
                source_id=self.source_id,
                status="failed",
                records=[],
                requests_made=self.requests_made,
                cache_hits=self.cache_hits,
                error_message=str(exc),
            )
