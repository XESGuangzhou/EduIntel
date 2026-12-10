# 关键技术决策记录 (DECISIONS)

## ADR-001：项目落地目录与本地工具链现状
- **日期**：2026-12-10
- **背景**：用户指定将项目生成内容放入桌面 `C:\Users\Admin（无密码）\Desktop\竞品分析`。环境检查显示当前机器未安装 Python、Node.js、Git（仅有 Windows PowerShell 5.1）。
- **决策**：
  1. 以 `C:\Users\Admin（无密码）\Desktop\竞品分析` 作为项目根目录初始化完整文档与配置。
  2. Phase 1 数据源审计同时提供原生 PowerShell 脚本（`scripts/audit_sources.ps1`，立即可执行）与 Python 脚本（`scripts/audit_sources.py`，待安装 Python 3.11+ 后作为标准脚本复用）。
- **影响**：无需等待用户安装环境即可在首轮完成真实的公开网页可达性与结构调查；Phase 2 开发前需用户安装 Python 3.11+。

## ADR-002：数据存储采用“本地 SQLite 优先、Schema 兼容 Supabase PostgreSQL”
- **日期**：2026-12-10
- **决策**：Phase 2–4 默认以本地 SQLite 运行开发与低成本采集，SQL 迁移脚本遵循标准 SQL 以便 Phase 6 无痛切换 Supabase PostgreSQL。
- **理由**：零外部账号依赖、零月费，方便非专业工程师本地验证与备份。
