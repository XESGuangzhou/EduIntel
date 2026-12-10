<script setup lang="ts">
import type { DashboardSnapshot } from '../types/intelligence'

defineProps<{ snapshot: DashboardSnapshot }>()
</script>

<template>
  <div class="stack">
    <div class="panel">
      <div class="panel-header">
        <div>
          <h3 class="panel-title">开班监测与自然季度分析（Q1–Q4）</h3>
          <p class="panel-subtitle">核心统计仅计入 3–18 岁青少儿英语线下班课；线上与 1 对 1 单独归类</p>
        </div>
        <span class="badge" :class="snapshot.quarterly_classes.has_any_real_class_data ? 'badge-real' : 'badge-missing'">
          {{ snapshot.quarterly_classes.has_any_real_class_data ? '已有真实班表' : '真实班级数据缺失 (null)' }}
        </span>
      </div>

      <div class="coverage-row">
        <div v-for="b in snapshot.quarterly_classes.coverage_by_brand" :key="b.brand_id" class="cov-item">
          <div class="cov-brand">{{ b.brand_name }}</div>
          <div class="cov-val mono">{{ b.observed_total_classes ?? 'null' }}</div>
          <span class="badge" :class="b.data_state === 'observed' ? 'badge-real' : 'badge-missing'">
            {{ b.data_state === 'observed' ? '已观测' : '未采集/缺失' }}
          </span>
        </div>
      </div>
    </div>

    <div v-if="!snapshot.quarterly_classes.has_any_real_class_data" class="panel empty-panel">
      <h4>当前尚无真实班级级入库数据（严格显示缺失，不虚构）</h4>
      <p class="muted">
        Phase 1 &amp; Phase 3 实测表明：星火教育与英孚教育官网不公开具体班表，新东方搜课未登录静态请求返回空结果，
        且三家均无 2026 年历史开班归档接口。系统遵循“绝不用估算值替代真实数据”原则，在此保留空态。
      </p>
      <div class="how-to">
        <strong>如何补充真实招生简章/课表数据：</strong>
        <ol>
          <li>复制模板文件 <code class="mono">templates/classes_import_template.csv</code> 并填入核实后的公开班表。</li>
          <li>运行导入命令：<code class="mono">.venv\Scripts\python.exe scripts/import_classes_csv.py --file 你的文件.csv</code></li>
          <li>刷新统计快照：<code class="mono">.venv\Scripts\python.exe scripts/generate_analytics.py</code></li>
        </ol>
      </div>
    </div>

    <div v-else class="panel">
      <div class="data-table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>季度</th>
              <th>品牌</th>
              <th>计划开班</th>
              <th>确认开班</th>
              <th>取消班级</th>
              <th>单校均班</th>
              <th>环比</th>
              <th>可比说明</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, idx) in snapshot.quarterly_classes.quarterly_offline_classes" :key="idx">
              <td class="mono">{{ row.quarter }}</td>
              <td>{{ row.brand_name }}</td>
              <td class="mono">{{ row.planned_classes ?? 'null' }}</td>
              <td class="mono">{{ row.confirmed_classes ?? 'null' }}</td>
              <td class="mono">{{ row.cancelled_classes ?? 'null' }}</td>
              <td class="mono">{{ row.avg_classes_per_campus ?? 'null' }}</td>
              <td class="mono">{{ row.qoq_pct !== null ? row.qoq_pct + '%' : '不可比较' }}</td>
              <td class="muted">{{ row.comparability_note }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<style scoped>
.stack { display: flex; flex-direction: column; gap: 16px; }
.coverage-row { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.cov-item {
  padding: 12px 14px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  background: var(--bg-surface-alt);
}
.cov-brand { font-size: 13px; color: var(--text-secondary); }
.cov-val { font-size: 22px; font-weight: 700; margin: 6px 0; }
.empty-panel h4 { margin: 0 0 8px; font-size: 15px; }
.empty-panel p { margin: 0 0 12px; font-size: 13px; }
.how-to {
  background: var(--bg-surface-alt);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 12px 16px;
  font-size: 13px;
}
.how-to ol { margin: 6px 0 0; padding-left: 18px; }
.how-to li { margin-bottom: 4px; }
@media (max-width: 768px) {
  .coverage-row { grid-template-columns: 1fr; }
}
</style>
