# EduIntel — 项目记忆与开发规范 (AGENTS.md)

## 1. 项目目标
**EduIntel（教育培训市场情报监测平台）**：针对广州3—18岁青少儿英语培训市场（初始品牌：新东方、星火教育、英孚教育），构建低成本、低维护、可溯源的竞品情报监测系统，涵盖校区监测、开班监测、历史快照、统计分析、证据管理与估算模型。

## 2. 核心原则（最高优先级）
- **真实优先**：禁止编造数据、网址、接口、采集结果或测试结果；缺失数据严格标 `null`，绝不默认填 `0`。
- **可溯源与分离**：真实数据、估算数据、原始证据、标准化数据严格分离；估算数据必须明确标注并输出区间。
- **合规底线**：不绕过登录、验证码、访问权限、反爬限制或平台禁止条款；不采集学生等个人隐私信息。
- **低成本与确定性**：优先免费/开源方案与确定性规则，仅在规则无法处理时可选调用 AI API，月运行成本目标 ≤ ¥100。
- **极简依赖**：不提前开发暂不需要的功能，避免过度拆分文件与无意义技术栈迁移。

## 3. 核心技术栈
- **采集与处理**：Python 3.11+（`httpx`/`requests`, `beautifulsoup4`, `pydantic`, 可选 `playwright`/本地OCR）+ 高德地图开放平台 POI API
- **存储**：Supabase PostgreSQL（生产）/ SQLite（本地开发与低成本模式）
- **前端**：Vue 3 + TypeScript + Vite + ECharts（GitHub Pages 静态部署）
- **自动化**：GitHub Actions（UTC cron，需换算北京时间）

## 4. 目录结构
```text
竞品分析/ (EduIntel)
├── AGENTS.md           # 本文件：会话快速恢复入口
├── README.md           # 项目说明与快速上手
├── .env.example        # 环境变量模板（严禁提交 .env）
├── config/             # 品牌、行政区、数据源注册表等配置
├── scripts/            # 审计与运维脚本
└── docs/               # 详细文档（按需查阅，勿重复拷贝）
```

## 5. 统一统计口径摘要
- **目标范围**：广州11区，3—18岁青少儿英语线下班课为主；线上/1v1/混合课单独分类，不混入线下班课开班量。
- **校区状态**：`active` / `inactive` / `relocated` / `suspected_closed` / `unverified`；英语业务状态：`confirmed` / `not_available` / `unknown`。
- **开班量**：区分计划开班量、确认开班量、在读班级量、新增开班量（按首次开课日期归属自然季度 Q1–Q4）。页面下架/满班/过开课日不能单独证明实际开课。
- **四级可信度**：A（实际开课可靠证据）/ B（官方计划开班证据）/ C（第三方或未充分核实）/ D（模型估算）。

## 6. 安全与 Token 节省规范
- 严禁在仓库、前端或日志中暴露 API Key、Supabase Service Role Key 或数据库密码。
- 每次新会话仅先读 `AGENTS.md` 和 `docs/STATUS.md`，再按任务精确检索相关文档与代码，不扫描 `node_modules`/`dist`/大日志/原始HTML。
- 采用最小必要修改；完成任务后更新 `docs/STATUS.md`，回复仅输出：完成事项、修改文件、测试结果、已知问题、下一步建议、需用户操作项。

## 7. 关键文档索引
- 业务需求：[docs/REQUIREMENTS.md](docs/REQUIREMENTS.md)
- 技术架构：[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- 数据源审计：[docs/SOURCE_AUDIT.md](docs/SOURCE_AUDIT.md)
- 数据源注册表：[config/sources.yaml](config/sources.yaml)
- 开发路线图：[docs/ROADMAP.md](docs/ROADMAP.md)
- 当前状态：[docs/STATUS.md](docs/STATUS.md)
- 技术决策：[docs/DECISIONS.md](docs/DECISIONS.md)
