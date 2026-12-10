# EduIntel 中文运维与日常使用手册 (MAINTENANCE)

本手册面向非专业软件工程师，所有常见维护操作均可通过修改配置文件或运行单条命令完成。
以下所有命令均在 `C:\Users\Admin（无密码）\Desktop\竞品分析` 目录下执行（PowerShell）。

---

## 1. 本地打开可视化看板（预览网站）
在项目根目录运行：
```powershell
cd frontend
npm run dev
```
终端会显示本地网址（通常为 `http://localhost:5173/`），用浏览器打开即可查看市场总览、广州 11 区校区分布、开班监测、交互式三情景估算模拟器与异常监控。按 `Ctrl + C` 停止预览。

## 2. 手动运行一次校区采集（省配额模式）
```powershell
.\.venv\Scripts\python.exe scripts/run_campus_mvp.py --source all --max-requests 25 --export-csv
.\.venv\Scripts\python.exe scripts/generate_analytics.py
```
- 7 天内重复运行同一查询会自动命中 `data/cache/` 本地缓存，**消耗 0 次高德 API 配额**。
- 加 `--dry-run` 可只测试抓取不写入正式数据库。
- 导出文件位于：`data/exports/campuses_gz.csv`（Excel 直接打开不乱码）。

## 3. 导入人工核实或公开招生简章/课表（补齐班级数据）
1. 复制模板文件 `templates/classes_import_template.csv` 为新文件（例如 `data/2026_brochure.csv`），用 Excel 填入真实数据（**未知项直接留空，不要填 0**）。
2. 先演练校验（不入库）：
   ```powershell
   .\.venv\Scripts\python.exe scripts/import_classes_csv.py --file data/2026_brochure.csv --dry-run
   ```
3. 确认无报错后正式入库并刷新前端快照：
   ```powershell
   .\.venv\Scripts\python.exe scripts/import_classes_csv.py --file data/2026_brochure.csv --export-csv
   .\.venv\Scripts\python.exe scripts/generate_analytics.py
   ```

## 4. 常见配置修改（无需改代码）
- **新增品牌或调整搜索/排除关键词**：编辑 `config/brands.yaml`。
- **新增城市或行政区**：编辑 `config/regions.yaml`。
- **调整课程分类或排除词（如成人/考研）**：编辑 `config/categories.yaml`。
- **启用/禁用数据源或修改采集频率**：编辑 `config/sources.yaml`。
- **修改估算参数**：
  - 临时试算：直接在前端「容量估算模拟」页面实时调整参数。
  - 永久保存：用 SQLite 工具更新 `data/eduintel.db` 中的 `estimation_parameters` 表，然后重新运行 `scripts/generate_analytics.py`。

## 5. 更换 API Key 与安全规范
- 本地更换高德 Key：用记事本打开根目录 `.env`，替换 `AMAP_API_KEY=` 后的值保存即可。
- GitHub Actions 线上配置：在 GitHub 仓库进入 **Settings → Secrets and variables → Actions → New repository secret**，名称填 `AMAP_API_KEY`，粘贴 Key。
- **严禁**将 `.env`、`data/eduintel.db` 或任何私有密钥提交到公开仓库（`.gitignore` 已默认屏蔽）。

## 6. 查看采集失败原因与运行自动化测试
- 查看最近采集失败原因：打开前端「采集与异常监控」页，或查看 `data/exports/dashboard_snapshot.json` 中的 `anomalies` 与 `recent_runs`。
- 运行全量离线单元测试（不消耗 API 配额）：
  ```powershell
  .\.venv\Scripts\pytest.exe -v
  ```

## 7. 数据备份与恢复
- **备份**：直接复制 `data/eduintel.db` 与 `config/` 文件夹到网盘或 U 盘即可完成全量备份。
- **恢复**：将备份的 `eduintel.db` 放回 `data/eduintel.db`，运行 `.\.venv\Scripts\python.exe scripts/generate_analytics.py` 即可恢复全部报表与前端快照。
