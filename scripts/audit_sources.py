"""
EduIntel Phase 1 数据源可行性审计脚本 (Python 3.11+ 标准库版，零第三方依赖)
用途：礼貌地检测候选网站可达性、重定向、robots.txt、页面标题与关键业务信号。
不绕过任何登录、验证码或反爬限制。
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

TARGETS = [
    {"id": "xdf_gz_home", "brand": "new_oriental", "name": "广州新东方官网", "url": "https://gz.xdf.cn/"},
    {"id": "xdf_gz_map", "brand": "new_oriental", "name": "广州新东方校区地图专题", "url": "https://gz.xdf.cn/zhuanti/ynmap/index.html"},
    {"id": "xdf_souke", "brand": "new_oriental", "name": "新东方搜课平台", "url": "https://souke.xdf.cn/"},
    {"id": "xdf_souke_gz", "brand": "new_oriental", "name": "新东方搜课-广州入口", "url": "https://souke.xdf.cn/Search?cid=4"},
    {"id": "xinghuo_home", "brand": "xinghuo", "name": "星火教育官网", "url": "https://www.xinghuo100.com/"},
    {"id": "ef_home", "brand": "ef", "name": "英孚教育中国官网", "url": "https://www.ef.com.cn/"},
    {"id": "ef_kids_gz", "brand": "ef", "name": "英孚青少儿英语-广州", "url": "https://www.ef.com.cn/englishfirst/kids/"},
    {"id": "keedu_home", "brand": "third_party", "name": "课edu第三方平台", "url": "https://www.keedu.cn/"},
    {"id": "jiaoyubao_home", "brand": "third_party", "name": "教育宝第三方平台", "url": "https://www.jiaoyubao.cn/"},
    {"id": "jiaoyubao_gz", "brand": "third_party", "name": "教育宝-广州站", "url": "https://gz.jiaoyubao.cn/"},
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


def fetch_url(url: str, timeout: int = 15) -> tuple[int | None, str | None, str | None, bytes, str | None]:
    req = urllib.request.Request(url, headers=HEADERS, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.geturl(), resp.headers.get("Content-Type"), resp.read(), None
    except urllib.error.HTTPError as exc:
        return exc.code, exc.geturl(), exc.headers.get("Content-Type"), b"", str(exc)
    except Exception as exc:  # noqa: BLE001
        return None, None, None, b"", str(exc)


def decode_body(raw: bytes, content_type: str | None) -> str:
    if not raw:
        return ""
    charset = "utf-8"
    if content_type and "charset=" in content_type.lower():
        m = re.search(r"charset=([^\s;]+)", content_type, re.I)
        if m:
            charset = m.group(1).strip("\"'")
    try:
        return raw.decode(charset, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def main() -> None:
    robots_cache: dict[str, dict[str, object]] = {}
    results: list[dict[str, object]] = []

    for target in TARGETS:
        parsed = urllib.parse.urlparse(target["url"])
        origin = f"{parsed.scheme}://{parsed.netloc}"

        if origin not in robots_cache:
            r_status, _, r_ct, r_bytes, r_err = fetch_url(f"{origin}/robots.txt", timeout=10)
            r_text = decode_body(r_bytes, r_ct)
            snippet = " | ".join(r_text.splitlines()[:15])[:300] if r_text else (r_err or "")
            robots_cache[origin] = {"status": r_status, "snippet": snippet}
            time.sleep(0.5)

        status, final_url, content_type, raw, err = fetch_url(target["url"])
        html = decode_body(raw, content_type)
        title_match = re.search(r"<title[^>]*>([\s\S]*?)</title>", html, re.I)
        title = re.sub(r"\s+", " ", title_match.group(1)).strip() if title_match else None

        signals = {
            "has_guangzhou": bool(re.search(r"广州|guangzhou", html, re.I)),
            "has_campus": bool(re.search(r"校区|学习中心|教学点|中心地址", html)),
            "has_english": bool(re.search(r"英语|English|KET|PET|剑桥", html, re.I)),
            "has_kids_youth": bool(re.search(r"少儿|青少|小学|初中|高中|素养|3-18|K12", html, re.I)),
            "has_class_info": bool(re.search(r"班号|开课|开班|课表|课时|剩余名额|报班", html)),
            "has_price": bool(re.search(r"学费|价格|¥|￥|\d{3,5}元", html)),
            "has_login_hint": bool(re.search(r"请登录|扫码登录|账号登录|login", html, re.I)),
            "has_captcha": bool(re.search(r"验证码|captcha|滑动验证|安全验证|人机验证", html, re.I)),
            "looks_spa": len(html) < 6000 and bool(re.search(r'id="app"|id="root"|__NEXT_DATA__|__NUXT__', html)),
        }

        rec = {
            "id": target["id"],
            "brand": target["brand"],
            "name": target["name"],
            "url": target["url"],
            "checked_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "http_status": status,
            "final_url": final_url,
            "content_type": content_type,
            "body_bytes": len(raw),
            "title": title,
            "robots_status": robots_cache[origin]["status"],
            "robots_snippet": robots_cache[origin]["snippet"],
            "signals": signals,
            "error": err,
        }
        results.append(rec)
        print(f"[{rec['id']}] {rec['name']} -> HTTP {status} | Final: {final_url} | Bytes: {len(raw)} | Title: {title} | Err: {err}")
        time.sleep(0.8)

    out_dir = Path(__file__).resolve().parent.parent / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "source_audit_raw.json"
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved raw audit JSON to: {out_path}")


if __name__ == "__main__":
    main()
