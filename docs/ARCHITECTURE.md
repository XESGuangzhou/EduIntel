# EduIntel 技术架构设计 (ARCHITECTURE)

## 1. 架构目标与技术选型理由
本系统定位于**低成本（月运行费用目标 ≤ ¥100）、低维护、可溯源**的商业情报平台，避免引入常驻后端服务器、Kubernetes、微服务或消息队列。

| 层级 | 选型 | 必要性说明 |
| :--- | :--- | :--- |
| 数据采集层 | Python 3.11+ (`httpx`, `beautifulsoup4`, 可选 `playwright`) + 高德 POI API | 生态成熟、开发与维护成本最低；静态优先、按需启用动态渲染 |
| 数据处理层 | Python (`pydantic`, 确定性规则引擎, 可选本地 OCR & 可选 AI 适配器) | 保证字段校验与确定性去重；无 AI Key 也能完整运行 |
| 数据存储层 | 本地 SQLite（开发/低成本） + Supabase PostgreSQL（云端生产） | 关系模型适配规范化实体与历史快照，免费额度可覆盖初期规模 |
| 前端展示层 | Vue 3 + TypeScript + Vite + ECharts + Lucide 图标 | 静态构建直出 GitHub Pages，零服务器运维成本，图表交互强 |
| 自动化调度 | GitHub Actions（UTC cron + 手动触发 + Dry Run） | 免费额度满足日/周级定时采集、异常检测与统计刷新 |

## 2. 数据流与可插拔适配器架构
```text
[config/*.yaml] -> [Collector Adapter] -> [Normalize & Deduplicate] -> [Validate & Evidence] -> [SQLite / Supabase] -> [SQL Views / Metrics] -> [Static Frontend]
```
- **统一采集器接口**：`discover` -> `fetch` -> `parse` -> `normalize` -> `validate` -> `save`。
- **采集优先级**：① 合规公开结构化接口 → ② 静态网页解析 → ③ 动态网页自动化 → ④ 公开海报/课表 OCR/规则提取 → ⑤ 人工导入与核实。
- **采集失败保护**：任务失败保留最近一次成功数据，绝不覆盖有效数据；写入 `collection_runs` 失败日志并标记数据可能过期。

## 3. 核心数据表规划（按需渐进建表）
初期仅创建业务实际需要的表，避免空表泛滥：
- 基础维度：`brands`、`regions`、`sources`
- 校区域：`campuses`、`campus_aliases`、`campus_snapshots`
- 课程与班级域：`courses`、`classes`、`class_source_mappings`、`class_snapshots`
- 证据与治理域：`evidence`、`collection_runs`、`review_queue`
- 估算域：`estimation_parameters`
- 统计输出：优先使用 SQL 视图或按需聚合查询，不建冗余指标表。
- 时间规范：库内统一 UTC，展示层转换为北京时间（UTC+8）；采集时间与业务发生时间分离。

## 4. 安全、合规与成本控制
- **密钥隔离**：全部敏感密钥经 `.env`（本地）或 GitHub Secrets（CI）注入；前端仅使用 Supabase `anon` key 并启用 Row Level Security（RLS），仅开放公开统计只读视图。
- **合规边界**：严格遵循 `robots.txt`、频率限制与地图平台数据许可；不绕过登录/验证码/反爬；不采集个人隐私信息。
- **成本防护**：配置每日请求上限、单源请求上限、HTTP 缓存、内容哈希去重、变化快照（无变化不重复写全量）、AI 月度 Token 预算上限（默认关闭）。
