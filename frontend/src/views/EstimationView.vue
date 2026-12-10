<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import type { DashboardSnapshot } from '../types/intelligence'
import EChartBox from '../components/EChartBox.vue'

const props = defineProps<{
  snapshot: DashboardSnapshot
  isDark: boolean
}>()

const selectedBrandId = ref(props.snapshot.capacity_estimation.by_brand[0]?.brand_id || 'new_oriental')

const currentBrand = computed(() =>
  props.snapshot.capacity_estimation.by_brand.find((b) => b.brand_id === selectedBrandId.value)
)

const form = reactive({
  effective_campuses: 0,
  avg_classrooms_per_campus: 10,
  effective_teaching_days_per_week: 3.5,
  slots_per_classroom_per_day: 3.5,
  classroom_utilization_rate: 0.55,
  target_english_class_share: 0.45,
  weekly_frequency_per_class: 1,
  effective_teaching_weeks_per_quarter: 12,
  avg_course_cycle_weeks: 16,
})

function syncFromBaseline() {
  const b = currentBrand.value
  if (!b) return
  form.effective_campuses = b.effective_campuses_used
  Object.assign(form, b.scenarios.baseline.params)
}

watch(selectedBrandId, syncFromBaseline, { immediate: true })

const liveCalc = computed(() => {
  const weekly =
    form.effective_campuses *
    form.avg_classrooms_per_campus *
    form.effective_teaching_days_per_week *
    form.slots_per_classroom_per_day *
    form.classroom_utilization_rate *
    form.target_english_class_share
  const active = form.weekly_frequency_per_class > 0 ? weekly / form.weekly_frequency_per_class : 0
  const qNew = form.avg_course_cycle_weeks > 0 ? (active * form.effective_teaching_weeks_per_quarter) / form.avg_course_cycle_weeks : 0
  return {
    weekly: Math.round(weekly),
    active: Math.round(active),
    qNew: Math.round(qNew),
  }
})

const scenarioChart = computed(() => {
  const b = currentBrand.value
  if (!b) return {}
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    legend: { bottom: 0 },
    grid: { top: 24, left: 48, right: 20, bottom: 38 },
    xAxis: { type: 'category', data: ['保守情景', '基准情景', '乐观情景', '当前交互试算'] },
    yAxis: { type: 'value', name: '估算班级数 (D级)' },
    series: [
      {
        name: '同期在读班级估算',
        type: 'bar',
        barMaxWidth: 34,
        itemStyle: { color: '#d97706' },
        data: [
          Math.round(b.scenarios.conservative.estimated_active_classes),
          Math.round(b.scenarios.baseline.estimated_active_classes),
          Math.round(b.scenarios.optimistic.estimated_active_classes),
          liveCalc.value.active,
        ],
      },
      {
        name: '季度新增开班估算',
        type: 'bar',
        barMaxWidth: 34,
        itemStyle: { color: '#b45309' },
        data: [
          Math.round(b.scenarios.conservative.estimated_quarterly_new_classes),
          Math.round(b.scenarios.baseline.estimated_quarterly_new_classes),
          Math.round(b.scenarios.optimistic.estimated_quarterly_new_classes),
          liveCalc.value.qNew,
        ],
      },
    ],
  }
})
</script>

<template>
  <div class="stack">
    <div class="notice-bar est">
      <strong>D 级估算模型免责声明：</strong>
      <span>{{ snapshot.capacity_estimation.disclaimer }}</span>
    </div>

    <div class="est-grid">
      <div class="panel">
        <div class="panel-header">
          <div>
            <h3 class="panel-title">交互式参数试算</h3>
            <p class="panel-subtitle">调整假设参数实时测算单品牌稳态容量区间</p>
          </div>
          <span class="badge badge-est">D级估算</span>
        </div>

        <div class="form-grid">
          <label class="field">
            <span>选择品牌</span>
            <select v-model="selectedBrandId" class="select">
              <option v-for="b in snapshot.capacity_estimation.by_brand" :key="b.brand_id" :value="b.brand_id">
                {{ b.brand_name }} (当前库内 {{ b.effective_campuses_used }} 校区)
              </option>
            </select>
          </label>
          <label class="field">
            <span>有效校区数量</span>
            <input v-model.number="form.effective_campuses" type="number" min="0" class="input" />
          </label>
          <label class="field">
            <span>单校区平均教室数</span>
            <input v-model.number="form.avg_classrooms_per_campus" type="number" step="0.5" min="1" class="input" />
          </label>
          <label class="field">
            <span>每周有效教学天数</span>
            <input v-model.number="form.effective_teaching_days_per_week" type="number" step="0.5" min="1" max="7" class="input" />
          </label>
          <label class="field">
            <span>每日每教室可排课次</span>
            <input v-model.number="form.slots_per_classroom_per_day" type="number" step="0.5" min="1" class="input" />
          </label>
          <label class="field">
            <span>教室利用率 (0–1)</span>
            <input v-model.number="form.classroom_utilization_rate" type="number" step="0.05" min="0.05" max="1" class="input" />
          </label>
          <label class="field">
            <span>目标英语班课占比 (0–1)</span>
            <input v-model.number="form.target_english_class_share" type="number" step="0.05" min="0.05" max="1" class="input" />
          </label>
          <label class="field">
            <span>每班每周上课频次</span>
            <input v-model.number="form.weekly_frequency_per_class" type="number" step="0.5" min="0.5" class="input" />
          </label>
          <label class="field">
            <span>季度有效教学周数</span>
            <input v-model.number="form.effective_teaching_weeks_per_quarter" type="number" step="1" min="1" max="14" class="input" />
          </label>
          <label class="field">
            <span>平均课程周期 (周)</span>
            <input v-model.number="form.avg_course_cycle_weeks" type="number" step="1" min="2" class="input" />
          </label>
        </div>

        <div class="live-result">
          <div>
            <div class="muted small">试算每周英语课次</div>
            <div class="res-num mono">{{ liveCalc.weekly }}</div>
          </div>
          <div>
            <div class="muted small">试算同期在读班级</div>
            <div class="res-num mono">{{ liveCalc.active }}</div>
          </div>
          <div>
            <div class="muted small">试算季度新增开班</div>
            <div class="res-num mono">{{ liveCalc.qNew }}</div>
          </div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header">
          <div>
            <h3 class="panel-title">{{ currentBrand?.brand_name }} — 三情景与交互试算对比</h3>
            <p class="panel-subtitle">
              保守—乐观区间：在读 {{ currentBrand?.active_classes_range?.join(' – ') }} 班 /
              季度新增 {{ currentBrand?.quarterly_new_classes_range?.join(' – ') }} 班
            </p>
          </div>
          <span class="badge badge-est">区间参考</span>
        </div>
        <EChartBox :option="scenarioChart" height="330px" :is-dark="isDark" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.stack { display: flex; flex-direction: column; gap: 16px; }
.est-grid { display: grid; grid-template-columns: 1fr 1.2fr; gap: 16px; }
.form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 12px; }
.field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--text-secondary); }
.live-result {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--border-subtle);
}
.small { font-size: 11.5px; }
.res-num { font-size: 20px; font-weight: 700; color: var(--accent-amber); }
@media (max-width: 1024px) {
  .est-grid { grid-template-columns: 1fr; }
}
</style>
