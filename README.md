# EduIntel — 广州青少儿英语培训竞品情报监测系统

**Education Market Intelligence Platform**

面向教育培训行业的轻量化竞品情报监测平台，聚焦广州11区3—18岁青少儿英语培训市场（初始覆盖：新东方、星火教育、英孚教育），具备真实数据采集、清洗去重、历史快照、统计分析、证据管理与容量估算能力。

## 核心特性（规划中）
- **配置驱动**：品牌、行政区、课程分类、数据源均通过 `config/*.yaml` 管理。
- **口径严谨**：严格区分 `0`、`null`、`estimated`、`partial`，四级可信度（A/B/C/D）可溯源。
- **低成本运维**：GitHub Actions + Supabase + GitHub Pages（或本地 SQLite），月运行成本目标 ≤ ¥100。

## 当前进度
查看 [docs/STATUS.md](docs/STATUS.md) 与 [docs/SOURCE_AUDIT.md](docs/SOURCE_AUDIT.md)。

## 快速开始（环境准备）
1. 安装 [Python 3.11+](https://www.python.org/downloads/)（勾选 `Add python.exe to PATH`）与 [Git](https://git-scm.com/downloads)。
2. 复制 `.env.example` 为 `.env` 并按需填入高德地图 API Key（详见 `docs/SOURCE_AUDIT.md`）。
3. 运行数据源验证脚本：
   - Windows PowerShell 原生验证（无需 Python）：`powershell -ExecutionPolicy Bypass -File .\scripts\audit_sources.ps1`
   - Python 版本验证：`python .\scripts\audit_sources.py`

## 文档导航
- [AGENTS.md](AGENTS.md) — AI 协作与项目记忆入口
- [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) — 完整业务需求与统计口径
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — 技术架构与安全/成本设计
- [docs/SOURCE_AUDIT.md](docs/SOURCE_AUDIT.md) — 真实数据源可行性审计报告
- [docs/ROADMAP.md](docs/ROADMAP.md) — 分阶段开发路线图
- [docs/STATUS.md](docs/STATUS.md) — 当前阶段状态与待办
- [docs/DECISIONS.md](docs/DECISIONS.md) — 关键技术决策记录
