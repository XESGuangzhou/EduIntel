"""基础异常检测模块（监测采集失败、数据骤降、待核实冲突与数据过期）。"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any


def detect_anomalies(conn: sqlite3.Connection, stale_days: int = 14) -> list[dict[str, Any]]:
    anomalies: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)

    # 1. 检查各数据源最近一次运行状态（失败 / 部分成功 / 结果突变为 0）
    latest_runs = conn.execute(
        """
        SELECT r.*
        FROM collection_runs r
        INNER JOIN (
            SELECT source_id, MAX(started_at_utc) AS max_ts
            FROM collection_runs
            WHERE is_dry_run = 0
            GROUP BY source_id
        ) latest ON latest.source_id = r.source_id AND latest.max_ts = r.started_at_utc
        """
    ).fetchall()

    for run in latest_runs:
        if run["status"] == "failed":
            anomalies.append(
                {
                    "severity": "error",
                    "code": "COLLECTION_RUN_FAILED",
                    "source_id": run["source_id"],
                    "message": f"数据源 {run['source_id']} 最近一次采集失败（已保留历史有效数据）: {run['error_message'] or '未知错误'}",
                    "suggested_action": "检查网络连接、目标站点结构变化或 API 配额，修复后手动重试。",
                }
            )
        elif run["status"] == "partial":
            anomalies.append(
                {
                    "severity": "warning",
                    "code": "COLLECTION_RUN_PARTIAL",
                    "source_id": run["source_id"],
                    "message": f"数据源 {run['source_id']} 最近一次采集仅部分完成: {run['error_message'] or ''}",
                    "suggested_action": "检查是否触发单次配额预算上限或部分页面超时，次日可利用本地缓存续跑。",
                }
            )
        elif run["records_fetched"] == 0:
            anomalies.append(
                {
                    "severity": "warning",
                    "code": "COLLECTION_ZERO_RECORDS",
                    "source_id": run["source_id"],
                    "message": f"数据源 {run['source_id']} 最近一次采集返回 0 条记录，可能存在页面结构变更。",
                    "suggested_action": "使用本地样本检查解析器规则，勿用空结果覆盖历史有效数据。",
                }
            )

    # 2. 检查已验证数据源是否长期未更新
    verified_sources = conn.execute(
        "SELECT source_id, source_name, last_success_at_utc FROM sources WHERE verification_status = 'verified' AND source_type != 'manual_or_ocr'"
    ).fetchall()
    for src in verified_sources:
        last_ts = src["last_success_at_utc"]
        if not last_ts:
            anomalies.append(
                {
                    "severity": "info",
                    "code": "SOURCE_NEVER_SUCCEEDED",
                    "source_id": src["source_id"],
                    "message": f"已验证数据源 {src['source_name']} 尚未有成功入库记录。",
                    "suggested_action": "执行对应采集命令完成首次入库。",
                }
            )
        else:
            try:
                dt = datetime.strptime(last_ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                if now - dt > timedelta(days=stale_days):
                    anomalies.append(
                        {
                            "severity": "warning",
                            "code": "SOURCE_STALE",
                            "source_id": src["source_id"],
                            "message": f"数据源 {src['source_name']} 超过 {stale_days} 天未成功更新（上次: {last_ts}）。",
                            "suggested_action": "触发定时或手动采集以刷新数据。",
                        }
                    )
            except ValueError:
                pass

    # 3. 检查待核实队列积压
    pending_reviews = conn.execute("SELECT COUNT(*) FROM review_queue WHERE status = 'pending'").fetchone()[0]
    if pending_reviews > 0:
        anomalies.append(
            {
                "severity": "info",
                "code": "REVIEW_QUEUE_PENDING",
                "source_id": "review_queue",
                "message": f"待核实队列中有 {pending_reviews} 条疑似重复或冲突记录等待人工确认。",
                "suggested_action": "复核 review_queue 决定合并或保留独立校区。",
            }
        )

    # 4. 检查真实班级数据覆盖缺口
    total_classes = conn.execute("SELECT COUNT(*) FROM classes").fetchone()[0]
    if total_classes == 0:
        anomalies.append(
            {
                "severity": "info",
                "code": "REAL_CLASS_DATA_MISSING",
                "source_id": "classes",
                "message": "当前尚无真实班级级入库数据（标记为缺失/null，未用虚构或估算值填充）。",
                "suggested_action": "通过 templates/classes_import_template.csv 导入公开招生简章/核实课表。",
            }
        )

    return anomalies
