"""采集器基类、数据模型与本地缓存工具。"""

from __future__ import annotations

import hashlib
import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class CampusCandidate(BaseModel):
    """统一校区候选数据结构（各采集器标准化输出）。"""

    brand_id: str
    source_id: str
    source_campus_id: str
    source_url: str
    city_id: str = "guangzhou"
    district_id: str | None = None
    district_name_zh: str | None = None
    name: str
    raw_address: str
    normalized_address: str = ""
    phone: str | None = None
    longitude: float | None = None
    latitude: float | None = None
    amap_poi_id: str | None = None
    operating_status: Literal["active", "inactive", "relocated", "suspected_closed", "unverified"] = "unverified"
    english_business_status: Literal["confirmed", "not_available", "unknown"] = "unknown"
    confidence_level: Literal["A", "B", "C", "D"] = "C"
    verification_status: Literal["verified", "unverified", "needs_review"] = "unverified"
    evidence_summary: str = ""
    raw_payload: dict[str, Any] = Field(default_factory=dict)


@dataclass
class CollectorResult:
    source_id: str
    status: Literal["success", "partial", "failed"] = "success"
    records: list[CampusCandidate] = field(default_factory=list)
    requests_made: int = 0
    cache_hits: int = 0
    error_message: str | None = None


class FileHttpCache:
    """简单文件级 JSON/文本缓存，避免重复消耗 API 配额。"""

    def __init__(self, cache_dir: Path, ttl_seconds: int = 7 * 86400) -> None:
        self.cache_dir = cache_dir
        self.ttl_seconds = ttl_seconds
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        return self.cache_dir / f"{sha256_text(key)}.json"

    def get(self, key: str) -> Any | None:
        path = self._path(key)
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if time.time() - float(data.get("ts", 0)) <= self.ttl_seconds:
                return data.get("payload")
        except Exception:  # noqa: BLE001
            return None
        return None

    def set(self, key: str, payload: Any) -> None:
        path = self._path(key)
        path.write_text(
            json.dumps({"ts": time.time(), "key": key, "payload": payload}, ensure_ascii=False),
            encoding="utf-8",
        )


class BaseCollector(ABC):
    """统一可插拔采集器接口：discover -> fetch -> parse -> normalize -> validate。"""

    source_id: str

    @abstractmethod
    def discover(self) -> list[dict[str, Any]]:
        """返回本次待采集任务列表。"""

    @abstractmethod
    def fetch(self, task: dict[str, Any]) -> Any:
        """抓取单个任务原始数据（可走缓存）。"""

    @abstractmethod
    def parse(self, raw_data: Any, task: dict[str, Any]) -> list[dict[str, Any]]:
        """解析原始数据为字典列表。"""

    @abstractmethod
    def normalize(self, parsed_items: list[dict[str, Any]], task: dict[str, Any]) -> list[CampusCandidate]:
        """转换为统一的 CampusCandidate 列表。"""

    def validate(self, candidates: list[CampusCandidate]) -> list[CampusCandidate]:
        """基础字段有效性过滤（过滤空名称或空地址）。"""
        return [c for c in candidates if c.name.strip() and c.raw_address.strip()]
