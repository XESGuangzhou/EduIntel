<script setup lang="ts">
import { computed, ref } from 'vue'
import { Download } from 'lucide-vue-next'
import type { DashboardSnapshot } from '../types/intelligence'
import { downloadCsv } from '../services/dataService'

const props = defineProps<{ snapshot: DashboardSnapshot }>()

const brandFilter = ref('all')
const districtFilter = ref('all')
const statusFilter = ref('all')
const keyword = ref('')

const districts = computed(() => props.snapshot.campus_overview.by_district.map((d) => d.district_name_zh))

const filteredCampuses = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return props.snapshot.campuses.filter((c) => {
    if (brandFilter.value !== 'all' && c.brand_id !== brandFilter.value) return false
    if (districtFilter.value !== 'all' && (c.district_name_zh || '未识别') !== districtFilter.value) return false
    if (statusFilter.value !== 'all' && c.verification_status !== statusFilter.value) return false
    if (kw && !(`${c.canonical_name} ${c.raw_address} ${c.phone || ''}`).toLowerCase().includes(kw)) return false
    return true
  })
})

function exportFiltered() {
  downloadCsv(
    'eduintel_gz_campuses_filtered.csv',
    ['品牌', '行政区', '校区名称', '公开地址', '电话', '营业状态', '英语业务', '可信度', '核实状态', '最近观测(北京时间)'],
    filteredCampuses.value.map((c) => [
      c.brand_name,
      c.district_name_zh || '未识别',
      c.canonical_name,
      c.raw_address,
      c.phone || '',
      c.operating_status,
      c.english_business_status,
      c.confidence_level,
      c.verification_status,
      c.last_seen_bj,
    ])
  )
}
</script>

<template>
  <div class="stack">
    <div class="panel">
      <div class="panel-header">
        <div>
          <h3 class="panel-title">广州 11 区校区分布矩阵（地图降级视图）</h3>
          <p class="panel-subtitle">未配置前端地图 JS Key 时，提供行政区矩阵与可筛选明细表联动</p>
        </div>
        <button class="btn btn-primary" @click="exportFiltered">
          <Download :size="14" /> 导出当前筛选 CSV ({{ filteredCampuses.length }})
        </button>
      </div>
      <div class="district-pills">
        <button
          class="pill"
          :class="{ active: districtFilter === 'all' }"
          @click="districtFilter = 'all'"
        >
          全部区域 ({{ snapshot.campuses.length }})
        </button>
        <button
          v-for="d in snapshot.campus_overview.by_district"
          :key="d.region_id"
          class="pill"
          :class="{ active: districtFilter === d.district_name_zh }"
          @click="districtFilter = d.district_name_zh"
        >
          {{ d.district_name_zh }} ({{ d.total_campuses }})
        </button>
      </div>
    </div>

    <div class="panel">
      <div class="toolbar">
        <input v-model="keyword" class="input search" placeholder="搜索校区名、地址或电话..." />
        <select v-model="brandFilter" class="select">
          <option value="all">全部品牌</option>
          <option value="new_oriental">新东方</option>
          <option value="ef">英孚教育</option>
          <option value="xinghuo">星火教育</option>
        </select>
        <select v-model="districtFilter" class="select">
          <option value="all">全部行政区</option>
          <option v-for="d in districts" :key="d" :value="d">{{ d }}</option>
          <option value="未识别">未识别</option>
        </select>
        <select v-model="statusFilter" class="select">
          <option value="all">全部核实状态</option>
          <option value="verified">已核实 (verified)</option>
          <option value="unverified">待核实 (unverified)</option>
          <option value="needs_review">疑似冲突 (needs_review)</option>
        </select>
      </div>

      <div class="data-table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>品牌</th>
              <th>行政区</th>
              <th>校区名称</th>
              <th>公开地址</th>
              <th>营业状态</th>
              <th>英语业务</th>
              <th>可信度</th>
              <th>核实状态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in filteredCampuses" :key="c.campus_id">
              <td><strong>{{ c.brand_name }}</strong></td>
              <td>{{ c.district_name_zh || '未识别' }}</td>
              <td>{{ c.canonical_name }}</td>
              <td class="addr-cell">
                <div>{{ c.raw_address }}</div>
                <div v-if="c.phone" class="muted mono small">{{ c.phone }}</div>
              </td>
              <td><span class="badge badge-missing">{{ c.operating_status }}</span></td>
              <td>
                <span class="badge" :class="c.english_business_status === 'confirmed' ? 'badge-real' : 'badge-missing'">
                  {{ c.english_business_status }}
                </span>
              </td>
              <td><span class="badge" :class="c.confidence_level === 'B' ? 'badge-real' : 'badge-missing'">{{ c.confidence_level }}级</span></td>
              <td>
                <span class="badge" :class="c.verification_status === 'needs_review' ? 'badge-est' : 'badge-missing'">
                  {{ c.verification_status }}
                </span>
              </td>
            </tr>
            <tr v-if="filteredCampuses.length === 0">
              <td colspan="8" class="empty-cell">当前筛选条件下无匹配校区记录</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<style scoped>
.stack { display: flex; flex-direction: column; gap: 16px; }
.district-pills { display: flex; flex-wrap: wrap; gap: 8px; }
.pill {
  padding: 5px 10px;
  border-radius: 6px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-surface-alt);
  color: var(--text-secondary);
  font-size: 12px;
  cursor: pointer;
}
.pill.active {
  background: var(--accent-primary);
  border-color: var(--accent-primary);
  color: #ffffff;
}
.toolbar { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }
.search { min-width: 240px; flex: 1; }
.addr-cell { max-width: 340px; }
.small { font-size: 11.5px; margin-top: 2px; }
.empty-cell { text-align: center; padding: 28px; color: var(--text-muted); }
</style>
