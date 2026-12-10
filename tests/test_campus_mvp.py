"""Phase 2 校区采集 MVP 自动化测试（纯本地固定样本，不访问真实外网）。"""

from __future__ import annotations

from pathlib import Path

import httpx

from collectors.base import CampusCandidate, CollectorResult
from collectors.maps.amap_poi import AmapPoiCollector
from collectors.websites.xdf_gz_ynmap import XdfGzYnmapCollector
from database.db import PROJECT_ROOT, init_db, seed_reference_data
from pipeline.ingest import export_campuses_csv, ingest_campus_result
from pipeline.normalize import (
    detect_district_from_text,
    infer_english_business_status,
    is_campus_specific_phone,
    normalize_address,
    normalize_phone,
)


def test_normalize_and_district_detection() -> None:
    assert normalize_address("广东省广州市 天河区体育东路118号（财富广场）") == "广州市天河区体育东路118号"
    assert detect_district_from_text("广州市番禺区汉溪大道东178号") == ("panyu", "番禺区")
    assert detect_district_from_text("黄埔区萝岗锐丰中心") == ("huangpu", "黄埔区")
    assert detect_district_from_text("未知区域测试地址") == (None, None)

    assert normalize_phone("020-88886666;400-123-4567") == "02088886666"
    assert is_campus_specific_phone("02088886666") is True
    assert is_campus_specific_phone("4009200725") is False

    assert infer_english_business_status("ef", "英孚教育(天河中心)") == "confirmed"
    assert infer_english_business_status("new_oriental", "新东方(东山口校区)") == "unknown"
    assert infer_english_business_status("new_oriental", "新东方少儿英语成长中心") == "confirmed"


def test_deduplication_idempotency_and_failure_protection(tmp_path: Path) -> None:
    conn = init_db(tmp_path / "test.db")
    seed_reference_data(conn, PROJECT_ROOT / "config")

    c1 = CampusCandidate(
        brand_id="new_oriental",
        source_id="amap_poi_gz",
        source_campus_id="B001",
        source_url="https://www.amap.com/place/B001",
        district_id="yuexiu",
        district_name_zh="越秀区",
        name="新东方(东山口校区)",
        raw_address="广州市越秀区署前路33号4楼",
        normalized_address=normalize_address("广州市越秀区署前路33号4楼"),
        phone="4008171818",
        longitude=113.295,
        latitude=23.124,
        amap_poi_id="B001",
        confidence_level="C",
    )
    # 另一校区共享同一广州总机座机 (020) 但地址与行政区不同，绝不能错误合并！
    c2 = CampusCandidate(
        brand_id="new_oriental",
        source_id="amap_poi_gz",
        source_campus_id="B002",
        source_url="https://www.amap.com/place/B002",
        district_id="tianhe",
        district_name_zh="天河区",
        name="新东方(体育东校区)",
        raw_address="广州市天河区体育东路118号3楼",
        normalized_address=normalize_address("广州市天河区体育东路118号3楼"),
        phone="02037799002",
        longitude=113.330,
        latitude=23.135,
        amap_poi_id="B002",
        confidence_level="C",
    )
    c1.phone = "02037799002"

    res1 = ingest_campus_result(conn, CollectorResult(source_id="amap_poi_gz", records=[c1, c2], requests_made=1))
    assert res1["inserted"] == 2
    assert conn.execute("SELECT COUNT(*) FROM campuses").fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM campus_snapshots").fetchone()[0] == 2

    # 幂等重复写入：不新增校区、不产生冗余快照
    res2 = ingest_campus_result(conn, CollectorResult(source_id="amap_poi_gz", records=[c1, c2], requests_made=0))
    assert res2["inserted"] == 0
    assert res2["updated"] == 2
    assert conn.execute("SELECT COUNT(*) FROM campuses").fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM campus_snapshots").fetchone()[0] == 2

    # 官网 B 级数据命中同地址 -> 合并并升级可信度与核实状态
    c1_official = CampusCandidate(
        brand_id="new_oriental",
        source_id="xdf_gz_ynmap",
        source_campus_id="xdf_001",
        source_url="https://gz.xdf.cn/zhuanti/ynmap/index.html",
        district_id="yuexiu",
        district_name_zh="越秀区",
        name="广州新东方(东山口校区)",
        raw_address="广东省广州市越秀区署前路33号4楼",
        normalized_address=normalize_address("广东省广州市越秀区署前路33号4楼"),
        operating_status="active",
        confidence_level="B",
        verification_status="verified",
    )
    ingest_campus_result(conn, CollectorResult(source_id="xdf_gz_ynmap", records=[c1_official], requests_made=1))
    row = conn.execute("SELECT operating_status, confidence_level, verification_status FROM campuses WHERE amap_poi_id = 'B001'").fetchone()
    assert (row["operating_status"], row["confidence_level"], row["verification_status"]) == ("active", "B", "verified")
    # 状态升级产生了 1 条新快照
    assert conn.execute("SELECT COUNT(*) FROM campus_snapshots").fetchone()[0] == 3

    # 近距离疑似重复（不同楼层不同 POI）：不强制合并，进入 review_queue
    c_near = CampusCandidate(
        brand_id="new_oriental",
        source_id="amap_poi_gz",
        source_campus_id="B003",
        source_url="https://www.amap.com/place/B003",
        district_id="yuexiu",
        district_name_zh="越秀区",
        name="新东方素质成长中心(东山口)",
        raw_address="广州市越秀区署前路33号6楼",
        normalized_address=normalize_address("广州市越秀区署前路33号6楼"),
        longitude=113.2951,
        latitude=23.1241,
        amap_poi_id="B003",
    )
    res_near = ingest_campus_result(conn, CollectorResult(source_id="amap_poi_gz", records=[c_near], requests_made=1))
    assert res_near["inserted"] == 1
    assert res_near["reviews_added"] == 1
    assert conn.execute("SELECT COUNT(*) FROM review_queue WHERE status = 'pending'").fetchone()[0] == 1

    # 采集失败保护：绝不覆盖或清空已有校区数据
    failed = CollectorResult(source_id="amap_poi_gz", status="failed", records=[], error_message="模拟网络超时")
    ingest_campus_result(conn, failed)
    assert conn.execute("SELECT COUNT(*) FROM campuses").fetchone()[0] == 3

    # CSV 导出测试
    csv_path = tmp_path / "out.csv"
    exported = export_campuses_csv(conn, csv_path)
    assert exported == 3
    text = csv_path.read_text(encoding="utf-8-sig")
    assert "新东方(东山口校区)" in text
    assert "(UTC+8)" in text


def test_xdf_ynmap_static_html_parser(tmp_path: Path) -> None:
    sample_html = """
    <html><body>
      <div class="campus-item">
        <h3>东山口校区</h3>
        <p>地址：广州市越秀区北京路238号名盛广场4楼</p>
      </div>
      <div class="campus-item">
        <h3>体育东学习中心</h3>
        <p>地址：广州市天河区体育东路118号裙楼3层</p>
      </div>
    </body></html>
    """
    collector = XdfGzYnmapCollector(cache_dir=tmp_path / "cache")
    parsed = collector.parse(sample_html, {"url": "https://gz.xdf.cn/zhuanti/ynmap/index.html"})
    cands = collector.validate(collector.normalize(parsed, {"url": "https://gz.xdf.cn/zhuanti/ynmap/index.html"}))
    assert len(cands) == 2
    assert cands[0].district_id == "yuexiu"
    assert cands[1].district_id == "tianhe"
    assert all(c.confidence_level == "B" and c.verification_status == "verified" for c in cands)


def test_amap_quota_guard_and_cache(tmp_path: Path) -> None:
    call_count = 0

    def mock_handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        kw = request.url.params.get("keywords", "")
        if kw == "星火教育":
            return httpx.Response(200, json={"status": "0", "infocode": "10003", "info": "DAILY_QUERY_OVER_LIMIT"})
        return httpx.Response(
            200,
            json={
                "status": "1",
                "infocode": "10000",
                "pois": [
                    {
                        "id": "B0FF123456",
                        "name": "新东方素质成长中心(中山四路)",
                        "cityname": "广州市",
                        "adcode": "440104",
                        "adname": "越秀区",
                        "address": "中山四路228号",
                        "location": "113.275,23.128",
                        "business": {"tel": "020-83339999"},
                    },
                    {
                        "id": "B0FF999999",
                        "name": "新东方烹饪学校(白云校区)",
                        "cityname": "广州市",
                        "adcode": "440111",
                        "adname": "白云区",
                        "address": "白云大道1号",
                        "location": "113.28,23.22",
                    },
                ],
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(mock_handler))
    collector = AmapPoiCollector(
        api_key="dummy_key_for_unit_test",
        config_dir=PROJECT_ROOT / "config",
        cache_dir=tmp_path / "cache",
        max_requests=10,
        http_client=client,
    )
    res = collector.run()
    # 烹饪学校应被 exclude_keywords 过滤掉，且遇到 10003 限额后安全保留已采数据返回 partial
    assert res.status == "partial"
    assert len(res.records) == 1
    assert res.records[0].amap_poi_id == "B0FF123456"
    assert res.records[0].district_id == "yuexiu"
    assert call_count == 2  # 1次新东方成功 + 1次星火触发10003后立即停止

    # 第二次运行：新东方查询应直接命中本地缓存
    collector2 = AmapPoiCollector(
        api_key="dummy_key_for_unit_test",
        config_dir=PROJECT_ROOT / "config",
        cache_dir=tmp_path / "cache",
        max_requests=10,
        http_client=client,
    )
    res2 = collector2.run()
    assert res2.cache_hits >= 1
    assert len(res2.records) == 1
