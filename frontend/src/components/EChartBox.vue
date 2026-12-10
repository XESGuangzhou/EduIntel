<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps<{
  option: echarts.EChartsCoreOption
  height?: string
  isDark?: boolean
}>()

const elRef = ref<HTMLDivElement | null>(null)
let chart: echarts.ECharts | null = null
let ro: ResizeObserver | null = null

function renderChart() {
  if (!elRef.value) return
  if (chart) {
    chart.dispose()
  }
  chart = echarts.init(elRef.value, props.isDark ? 'dark' : undefined)
  chart.setOption({
    backgroundColor: 'transparent',
    ...props.option,
  })
}

onMounted(() => {
  renderChart()
  if (elRef.value) {
    ro = new ResizeObserver(() => chart?.resize())
    ro.observe(elRef.value)
  }
})

watch(
  () => [props.option, props.isDark],
  () => renderChart(),
  { deep: true }
)

onBeforeUnmount(() => {
  ro?.disconnect()
  chart?.dispose()
})
</script>

<template>
  <div ref="elRef" :style="{ width: '100%', height: height || '300px' }"></div>
</template>
