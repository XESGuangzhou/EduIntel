<script setup lang="ts">
import { computed } from 'vue'
import type { DashboardSnapshot } from '../types/intelligence'
import EChartBox from '../components/EChartBox.vue'

const props = defineProps<{
  snapshot: DashboardSnapshot
  isDark: boolean
}>()

const totals = computed(() => props.snapshot.campus_overview.totals)
const hasClasses = computed(() => props.snapshot.quarterly_classes.has_any_real_class_data)

const totalEstRange = computed(() => {
  const brands = props.snapshot.capacity_estimation.by_brand
  const low = brands.reduce((s, b) => s + (b.quarterly_new_classes_range?.[0] ?? 0), 0)
  const high = brands.reduce((s, b) => s + (b.quarterly_new_classes_range?.[1] ?? 0), 0)
  return [low, high]
})

const brandCampusChart = computed(() => {
  const items = props.snapshot.campus_overview.by_brand
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    legend: { bottom: 0, textStyle: { fontSize: 12 } },
    grid: { top: 20, left: 40, right: 20, bottom: 38 },
    xAxis: { type: 'category', data: items.map((i) => i.brand_name) },
    yAxis: { type: 'value', name: '校区数' },
    series: [
      { name: '候选校区数', type: 'bar', data: items.map((i) => i.candidate_campuses), itemStyle: { color: '#1d4ed8' }, barMaxWidth: 36 },
      { name: '已官网核实', type: 'bar', data: items.map((i) => i.verified_campuses), itemStyle: { color: '#0d9488' }, barMaxWidth: 36 },
      { name: '明确青少儿英语业务', type: 'bar', data: items.map((i) => i.english_confirmed_campuses), itemStyle: { color: '#475569' }, barMaxWidth: 36 },
    ],
  }
})

const districtChart = computed(() => {
  const dists = props.snapshot.campus_overview.by_district
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    legend: { bottom: 0, textStyle: { fontSize: 12 } },
    grid: { top: 20, left: 40, right: 16, bottom: 48 },
    xAxis: { type: 'category', data: dists.map((d) => d.district_name_zh), axisLabel: { interval: 0, rotate: 20 } },
    yAxis: { type: 'value', name: '校区数' },
    series: [
      { name: '新东方', type: 'bar', stack: 'total', data: dists.map((d) => d.new_oriental), itemStyle: { color: '#1d4ed8' }, barMaxWidth: 28 },
      { name: '英孚教育', type: 'bar', stack: 'total', data: dists.map((d) => d.ef), itemStyle: { color: '#0d9488' }, barMaxWidth: 28 },
      { name: '星火教育', type: 'bar', stack: 'total', data: dists.map((d) => d.xinghuo), itemStyle: { color: '#ea580c' }, barMaxWidth: 28 },
    ],
  }
})

const confidenceChart = computed(() => {
  const dist = props.snapshot.campus_overview.confidence_distribution
  const data = [
    { name: 'A级 (可靠实证)', value: dist.A || 0, itemStyle: { color: '#15803d' } },
    { name: 'B级 (官方公开)', value: dist.B || 0, itemStyle: { color: '#2563eb' } },
    { name: 'C级 (地图/待核实)', value: dist.C || 0, itemStyle: { color: '#64748b' } },
    { name: 'D级 (模型估算)', value: dist.D || 0, itemStyle: { color: '#d97706' } },
  ].filter((d) => d.value > 0)

  return {
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
    legend: { bottom: 0, textStyle: { fontSize: 12 } },
    series: [
      {
        type: 'pie',
        radius: ['45%', '72%'],
        center: ['50%', '44%'],
        label: { formatter: '{b}\n{c}' },
        data,
      },
    ],
  }
})
</script>

<template>
  <div class="stack">
    <div class="kpi-grid">
      <div class="panel kpi">
        <div class="kpi-top">
          <span class="kpi-label">广州候选校区总数</span>
          <span class="badge badge-real">真实采集</span>
        </div>
        <div class="kpi-value">{{ totals.candidate_campuses }}</div>
        <div class="kpi-foot">覆盖 {{ totals.districts_covered }} / {{ totals.districts_total }} 个行政区</div>
      </div>

      <div class="panel kpi">
        <div class="kpi-top">
          <span class="kpi-label">已官网核实 / 明确英语业务</span>
          <span class="badge badge-real">真实采集</span>
        </div>
        <div class="kpi-value">{{ totals.verified_campuses }} <span class="muted">/ {{ totals.english_confirmed_campuses }}</span></div>
        <div class="kpi-foot">地图 POI 需交叉核验后升级为已核实</div>
      </div>

      <div class="panel kpi">
        <div class="kpi-top">
          <span class="kpi-label">计划开班量 / 确认开班量</span>
          <span class="badge badge-missing">{{ hasClasses ? '真实采集' : '数据缺失' }}</span>
        </div>
        <div class="kpi-value mono">{{ hasClasses ? snapshot.classes.length : 'null' }}</div>
        <div class="kpi-foot">严禁将未采集数据默认填 0</div>
      </div>

      <div class="panel kpi kpi-est">
        <div class="kpi-top">
          <span class="kpi-label">三品牌季度新增开班估算区间</span>
          <span class="badge badge-est">D级估算</span>
        </div>
        <div class="kpi-value">{{ totalEstRange[0] }} – {{ totalEstRange[1] }}</div>
        <div class="kpi-foot">基于候选校区稳态容量模型，非真实经营数据</div>
      </div>
    </div>

    <div class="notice-bar">
      <strong>数据覆盖与口径说明：</strong>
      <span>
        当前已通过高德 POI 与新东方官网沉淀 {{ totals.candidate_campuses }} 条广州候选校区；
        真实班级数据尚待通过招生简章/课表导入，2026 年历史及未覆盖指标严格保持 <code class="mono">null</code>，不计算三家市场占比。
      </span>
    </div>

    <div class="charts-row">
      <div class="panel">
        <div class="panel-header">
          <div>
            <h3 class="panel-title">各品牌广州校区覆盖对比</h3>
            <p class="panel-subtitle">来源：高德开放平台 POI (types=141400) + 广州新东方官网专题</p>
          </div>
          <span class="badge badge-real">真实数据</span>
        </div>
        <EChartBox :option="brandCampusChart" height="280px" :is-dark="isDark" />
      </div>

      <div class="panel">
        <div class="panel-header">
          <div>
            <h3 class="panel-title">校区数据可信度分布</h3>
            <p class="panel-subtitle">遵循 A/B/C/D 四级可信度体系</p>
          </div>
          <span class="badge badge-real">真实数据</span>
        </div>
        <EChartBox :option="confidenceChart" height="280px" :is-dark="isDark" />
      </div>
    </div>

    <div class="panel">
      <div class="panel-header">
        <div>
          <h3 class="panel-title">广州 11 个行政区竞争格局（按候选校区分布）</h3>
          <p class="panel-subtitle">天河、海珠、越秀、番禺为核心密集区；从化区当前样本为空</p>
        </div>
        <span class="badge badge-real">真实数据</span>
      </div>
      <EChartBox :option="districtChart" height="310px" :is-dark="isDark" />
    </div>
  </div>
</template>

<style scoped>
.stack { display: flex; flex-direction: column; gap: 16px; }
.kpi-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
.kpi-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.kpi-label { font-size: 12.5px; color: var(--text-secondary); font-weight: 500; }
.kpi-value { font-size: 26px; font-weight: 700; margin: 8px 0 4px; letter-spacing: -0.02em; }
.kpi-foot { font-size: 11.5px; color: var(--text-muted); }
.kpi-est { border-top: 2px solid var(--accent-amber); }
.charts-row { display: grid; grid-template-columns: 1.5fr 1fr; gap: 16px; }
@media (max-width: 1024px) {
  .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .charts-row { grid-template-columns: 1fr; }
}
@media (max-width: 640px) {
  .kpi-grid { grid-template-columns: 1fr; }
}
</style>
