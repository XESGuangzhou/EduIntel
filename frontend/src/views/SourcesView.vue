<script setup lang="ts">
import type { DashboardSnapshot } from '../types/intelligence'

defineProps<{ snapshot: DashboardSnapshot }>()

function statusClass(status: string) {
  if (status === 'verified' || status === 'success') return 'badge-real'
  if (status === 'failed' || status === 'restricted' || status === 'unavailable') return 'badge-error'
  return 'badge-est'
}
</script>

<template>
  <div class="stack">
    <div class="panel">
      <div class="panel-header">
        <div>
          <h3 class="panel-title">异常检测与运维提醒 ({{ snapshot.anomalies.length }})</h3>
          <p class="panel-subtitle">自动检测采集失败、数据缺失、长期未更新与待核实冲突队列</p>
        </div>
      </div>
      <div class="anomaly-list">
        <div v-for="(a, i) in snapshot.anomalies" :key="i" class="anomaly-item">
          <div class="anomaly-head">
            <span class="badge" :class="a.severity === 'error' ? 'badge-error' : a.severity === 'warning' ? 'badge-est' : 'badge-missing'">
              {{ a.severity.toUpperCase() }}
            </span>
            <code class="mono">{{ a.code }}</code>
            <span class="muted">({{ a.source_id }})</span>
          </div>
          <div class="anomaly-msg">{{ a.message }}</div>
          <div class="anomaly-act muted">建议操作：{{ a.suggested_action }}</div>
        </div>
      </div>
    </div>

    <div class="panel">
      <div class="panel-header">
        <div>
          <h3 class="panel-title">数据源注册表状态</h3>
          <p class="panel-subtitle">仅 verified 且符合访问规则的数据源允许自动采集</p>
        </div>
      </div>
      <div class="data-table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>数据源 ID</th>
              <th>名称</th>
              <th>采集方式</th>
              <th>可信度</th>
              <th>验证状态</th>
              <th>最近成功 (北京时间)</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in snapshot.sources" :key="s.source_id">
              <td class="mono">{{ s.source_id }}</td>
              <td>{{ s.source_name }}</td>
              <td class="mono">{{ s.collector_type }}</td>
              <td><span class="badge badge-missing">{{ s.reliability_level }}级</span></td>
              <td><span class="badge" :class="statusClass(s.verification_status)">{{ s.verification_status }}</span></td>
              <td class="mono">{{ s.last_success_bj || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="panel">
      <div class="panel-header">
        <div>
          <h3 class="panel-title">最近采集运行记录</h3>
          <p class="panel-subtitle">展示请求数、新增/更新与失败保护记录</p>
        </div>
      </div>
      <div class="data-table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>运行时间 (北京时间)</th>
              <th>数据源</th>
              <th>状态</th>
              <th>API请求</th>
              <th>抓回 / 新增 / 更新</th>
              <th>错误信息</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in snapshot.recent_runs" :key="r.run_id">
              <td class="mono">{{ r.started_bj }}</td>
              <td class="mono">{{ r.source_id }}</td>
              <td><span class="badge" :class="statusClass(r.status)">{{ r.status }}</span></td>
              <td class="mono">{{ r.requests_made }}</td>
              <td class="mono">{{ r.records_fetched }} / {{ r.records_inserted }} / {{ r.records_updated }}</td>
              <td class="muted">{{ r.error_message || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<style scoped>
.stack { display: flex; flex-direction: column; gap: 16px; }
.anomaly-list { display: flex; flex-direction: column; gap: 10px; }
.anomaly-item {
  padding: 10px 12px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  background: var(--bg-surface-alt);
}
.anomaly-head { display: flex; align-items: center; gap: 8px; font-size: 12px; margin-bottom: 4px; }
.anomaly-msg { font-size: 13px; font-weight: 500; }
.anomaly-act { font-size: 12px; margin-top: 3px; }
</style>
