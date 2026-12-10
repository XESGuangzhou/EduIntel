# EduIntel 项目当前状态 (STATUS)

- **最后更新**：2026-12-10（北京时间）
- **项目根目录**：`C:\Users\Admin（无密码）\Desktop\竞品分析`
- **当前阶段**：**Phase 0–5 核心闭环与运维文档全部就绪**；等待用户补充真实招生简章/课表数据，以及按需推送至 GitHub 启用线上自动化

## 已完成事项
- [x] Phase 0：项目骨架、核心文档，本机已安装 Python 3.12.10（`.venv`）、Git 2.47.1 与 Node.js 22.14.0 LTS
- [x] Phase 1：真实数据源可行性验证与 `docs/SOURCE_AUDIT.md`、`config/sources.yaml`
- [x] Phase 2：校区采集 MVP，仅耗 8 次高德 API 配额落库 **88 条广州真实候选校区**并导出 `data/exports/campuses_gz.csv`
- [x] Phase 3：课程与班级表、确定性课程分类（严排成人/大学英语、分离线上/1v1）、去重快照与人工简章 CSV 导入通道
- [x] Phase 4：自然季度统计与可比性保护、三情景 D 级容量估算模型、异常检测与只读快照导出（`dashboard_snapshot.json`）
- [x] Phase 5（前端可视化看板）：Vue 3 + TypeScript + Vite + ECharts + Lucide 静态看板（深浅色主题、市场总览、广州11区校区分布与筛选导出、开班空态展示、交互式三情景估算模拟器、采集与异常监控），生产构建验证通过
- [x] Phase 6/7 基础准备：GitHub Actions 定时采集与 GitHub Pages 部署工作流（`.github/workflows/weekly_collect_and_deploy.yml`）、中文运维手册（`docs/MAINTENANCE.md`）

## 最近测试结果
- `.venv\Scripts\pytest.exe -v`：**11 passed in 1.83s**（离线固定样本测试全绿）。
- `frontend/npm run build`：**构建通过**（`vite v6.4.6`, `built in 5.50s`, 输出 `frontend/dist`）。
- 真实快照同步：`scripts/generate_analytics.py` 已将真实 88 校区 + 9 条 2026 新东方 B 级计划开班样本（来源：`广州青少儿英语竞品_2026分季度招生资料.md`，已导出至 `data/exports/classes_gz.csv`）同步写入 `frontend/public/data/dashboard_snapshot.json`。英孚与星火因暂无具体单班班号/排期明细，独立班级数严格保持 `null`（不可比，暂不计算占比）。

## 待办与后续演进
1. 用户提供三家机构公开招生简章/核实课表 CSV 后，通过 `scripts/import_classes_csv.py` 导入并刷新前端看板。
2. 人工复核 `review_queue` 中 5 条疑似同楼/近距离冲突校区，并按需校准 `estimation_parameters` 参数。
3. 如需公网发布：创建 GitHub 仓库、配置 `AMAP_API_KEY` Secret 并开启 GitHub Pages（如后续数据量扩大再按需启用 Supabase PostgreSQL + RLS）。
