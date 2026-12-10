"""高德地图开放平台 POI 采集器（省配额设计：全市优先 + 本地缓存 + 硬预算上限 + 限额保护）。"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import httpx
import yaml

from collectors.base import BaseCollector, CampusCandidate, CollectorResult, FileHttpCache
from pipeline.normalize import (
    detect_district_from_text,
    infer_english_business_status,
    normalize_address,
    normalize_phone,
)

AMAP_V5_TEXT_URL = "https://restapi.amap.com/v5/place/text"
QUOTA_ERROR_CODES = {"10003", "10004", "10019", "10020", "10021", "10044"}

# 省配额核心关键词：每个品牌 1–2 个高召回主词即可覆盖广州绝大多数校区
CORE_KEYWORDS_BY_BRAND: dict[str, list[str]] = {
    "new_oriental": ["新东方"],
    "xinghuo": ["星火教育"],
    "ef": ["英孚", "EF英语"],
}


class AmapQuotaExceededError(RuntimeError):
    """高德配额或 QPS 超限时抛出的受控异常。"""


class AmapPoiCollector(BaseCollector):
    source_id = "amap_poi_gz"

    def __init__(
        self,
        api_key: str,
        config_dir: Path,
        cache_dir: Path,
        max_requests: int = 35,
        max_pages_per_query: int = 5,
        keyword_mode: str = "core",
        cache_ttl_days: int = 7,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.api_key = api_key.strip()
        self.config_dir = config_dir
        self.cache = FileHttpCache(cache_dir / "amap_poi", ttl_seconds=cache_ttl_days * 86400)
        self.max_requests = max_requests
        self.max_pages_per_query = max_pages_per_query
        self.keyword_mode = keyword_mode
        self._client = http_client

        brands_cfg = yaml.safe_load((config_dir / "brands.yaml").read_text(encoding="utf-8"))
        self.brands: dict[str, dict[str, Any]] = {
            b["brand_id"]: b for b in brands_cfg.get("brands", []) if b.get("enabled", True)
        }
        regions_cfg = yaml.safe_load((config_dir / "regions.yaml").read_text(encoding="utf-8"))
        self.gz_city = regions_cfg["cities"][0]
        self.adcode_to_district: dict[str, tuple[str, str]] = {
            str(d["adcode"]): (d["district_id"], d["name_zh"]) for d in self.gz_city.get("districts", [])
        }

        self.requests_made = 0
        self.cache_hits = 0

    def discover(self) -> list[dict[str, Any]]:
        tasks: list[dict[str, Any]] = []
        for brand_id, b in self.brands.items():
            if self.keyword_mode == "core":
                keywords = CORE_KEYWORDS_BY_BRAND.get(brand_id, b.get("map_keywords", [])[:1])
            else:
                keywords = b.get("map_keywords", [])
            for kw in keywords:
                tasks.append(
                    {
                        "brand_id": brand_id,
                        "keyword": kw,
                        "region": str(self.gz_city["adcode"]),
                        "exclude_keywords": b.get("exclude_keywords", []),
                    }
                )
        return tasks

    def fetch(self, task: dict[str, Any]) -> list[dict[str, Any]]:
        """按页拉取高德 v5 POI；优先命中本地缓存，严格遵守 max_requests 预算。"""
        pages_payload: list[dict[str, Any]] = []
        page_size = 25

        for page_num in range(1, self.max_pages_per_query + 1):
            poi_types = "141400"  # 科教文化服务 -> 培训机构
            cache_key = f"amap_v5|types={poi_types}|region={task['region']}|kw={task['keyword']}|page={page_num}|size={page_size}"
            cached = self.cache.get(cache_key)
            if cached is not None:
                self.cache_hits += 1
                pages_payload.append(cached)
                if len(cached.get("pois", [])) < page_size:
                    break
                continue

            if self.requests_made >= self.max_requests:
                raise AmapQuotaExceededError(f"已达本次运行最大请求预算上限 ({self.max_requests})，安全停止。")

            if not self.api_key:
                raise RuntimeError("未配置 AMAP_API_KEY，无法调用高德地图 API。")

            params = {
                "key": self.api_key,
                "keywords": task["keyword"],
                "region": task["region"],
                "city_limit": "true",
                "types": poi_types,
                "page_size": str(page_size),
                "page_num": str(page_num),
                "show_fields": "business",
            }
            data = self._http_get_json(params)
            self.requests_made += 1

            status = str(data.get("status", "0"))
            infocode = str(data.get("infocode", ""))
            if status != "1":
                if infocode in QUOTA_ERROR_CODES:
                    raise AmapQuotaExceededError(
                        f"高德 API 返回限额/频控错误 infocode={infocode}, info={data.get('info')}"
                    )
                raise RuntimeError(f"高德 API 请求失败: infocode={infocode}, info={data.get('info')}")

            self.cache.set(cache_key, data)
            pages_payload.append(data)

            pois = data.get("pois", [])
            if len(pois) < page_size:
                break
            time.sleep(0.35)

        return pages_payload

    def _http_get_json(self, params: dict[str, str]) -> dict[str, Any]:
        if self._client is not None:
            resp = self._client.get(AMAP_V5_TEXT_URL, params=params, timeout=15.0)
            resp.raise_for_status()
            return resp.json()
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(AMAP_V5_TEXT_URL, params=params)
            resp.raise_for_status()
            return resp.json()

    def parse(self, raw_data: Any, task: dict[str, Any]) -> list[dict[str, Any]]:
        pois: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for page in raw_data:
            for poi in page.get("pois", []):
                poi_id = str(poi.get("id") or "").strip()
                if poi_id and poi_id in seen_ids:
                    continue
                if poi_id:
                    seen_ids.add(poi_id)
                pois.append(poi)
        return pois

    def normalize(self, parsed_items: list[dict[str, Any]], task: dict[str, Any]) -> list[CampusCandidate]:
        brand_id = task["brand_id"]
        excludes = [e.lower() for e in task.get("exclude_keywords", [])]
        brand_must_tokens = {
            "new_oriental": ("新东方",),
            "xinghuo": ("星火",),
            "ef": ("英孚", "ef", "english first"),
        }.get(brand_id, ())

        candidates: list[CampusCandidate] = []
        for poi in parsed_items:
            name = str(poi.get("name") or "").strip()
            if not name:
                continue
            name_lower = name.lower()
            if brand_must_tokens and not any(tok in name_lower for tok in brand_must_tokens):
                continue
            if any(ex in name_lower for ex in excludes):
                continue

            cityname = str(poi.get("cityname") or "")
            if cityname and "广州" not in cityname:
                continue

            adcode = str(poi.get("adcode") or "").strip()
            adname = str(poi.get("adname") or "").strip()
            raw_addr = str(poi.get("address") or "").strip()
            if not raw_addr:
                raw_addr = f"广州市{adname}{name}"
            elif "广州" not in raw_addr:
                raw_addr = f"广州市{adname}{raw_addr}"

            district_id, district_name = self.adcode_to_district.get(adcode, (None, None))
            if not district_id:
                district_id, district_name = detect_district_from_text(f"{adname} {raw_addr}")

            lng, lat = None, None
            loc = str(poi.get("location") or "")
            if "," in loc:
                parts = loc.split(",", 1)
                try:
                    lng, lat = float(parts[0]), float(parts[1])
                except ValueError:
                    lng, lat = None, None

            business = poi.get("business") if isinstance(poi.get("business"), dict) else {}
            raw_tel = str(business.get("tel") or poi.get("tel") or "").strip()
            phone = normalize_phone(raw_tel)

            poi_id = str(poi.get("id") or "").strip()
            candidates.append(
                CampusCandidate(
                    brand_id=brand_id,
                    source_id=self.source_id,
                    source_campus_id=poi_id or f"{brand_id}:{name}",
                    source_url=f"https://www.amap.com/place/{poi_id}" if poi_id else AMAP_V5_TEXT_URL,
                    city_id="guangzhou",
                    district_id=district_id,
                    district_name_zh=district_name,
                    name=name,
                    raw_address=raw_addr,
                    normalized_address=normalize_address(raw_addr),
                    phone=phone,
                    longitude=lng,
                    latitude=lat,
                    amap_poi_id=poi_id or None,
                    operating_status="unverified",
                    english_business_status=infer_english_business_status(brand_id, name),
                    confidence_level="C",
                    verification_status="unverified",
                    evidence_summary=f"高德POI({poi_id}) {name} | {raw_addr}",
                    raw_payload={
                        "id": poi_id,
                        "name": name,
                        "type": poi.get("type"),
                        "adname": adname,
                        "address": poi.get("address"),
                        "tel": raw_tel,
                    },
                )
            )
        return candidates

    def run(self) -> CollectorResult:
        all_records: list[CampusCandidate] = []
        seen_poi: set[str] = set()
        status: str = "success"
        err_msg: str | None = None

        for task in self.discover():
            try:
                raw = self.fetch(task)
                parsed = self.parse(raw, task)
                normalized = self.validate(self.normalize(parsed, task))
                for rec in normalized:
                    dedup_key = rec.amap_poi_id or f"{rec.brand_id}|{rec.normalized_address}"
                    if dedup_key in seen_poi:
                        continue
                    seen_poi.add(dedup_key)
                    all_records.append(rec)
            except AmapQuotaExceededError as exc:
                status = "partial" if all_records else "failed"
                err_msg = str(exc)
                break
            except Exception as exc:  # noqa: BLE001
                status = "partial" if all_records else "failed"
                err_msg = str(exc)

        return CollectorResult(
            source_id=self.source_id,
            status=status,  # type: ignore[arg-type]
            records=all_records,
            requests_made=self.requests_made,
            cache_hits=self.cache_hits,
            error_message=err_msg,
        )
