<script setup lang="ts">
import { onMounted, ref } from 'vue'
import {
  Activity,
  BarChart3,
  BookOpen,
  Building2,
  Calculator,
  Moon,
  Sun,
} from 'lucide-vue-next'
import type { DashboardSnapshot } from './types/intelligence'
import { fetchDashboardSnapshot } from './services/dataService'
import OverviewView from './views/OverviewView.vue'
import CampusesView from './views/CampusesView.vue'
import ClassesView from './views/ClassesView.vue'
import EstimationView from './views/EstimationView.vue'
import SourcesView from './views/SourcesView.vue'

type TabId = 'overview' | 'campuses' | 'classes' | 'estimation' | 'sources'

const activeTab = ref<TabId>('overview')
const isDark = ref(false)
const loading = ref(true)
const errorMsg = ref<string | null>(null)
const snapshot = ref<DashboardSnapshot | null>(null)

const navItems: Array<{ id: TabId; label: string; icon: any }> = [
  { id: 'overview', label: '市场总览', icon: BarChart3 },
  { id: 'campuses', label: '广州校区分布', icon: Building2 },
  { id: 'classes', label: '开班与季度分析', icon: BookOpen },
  { id: 'estimation', label: '容量估算模拟', icon: Calculator },
  { id: 'sources', label: '采集与异常监控', icon: Activity },
]

function toggleTheme() {
  isDark.value = !isDark.value
  document.documentElement.setAttribute('data-theme', isDark.value ? 'dark' : 'light')
}

onMounted(async () => {
  try {
    snapshot.value = await fetchDashboardSnapshot()
  } catch (err: any) {
    errorMsg.value = err?.message || '数据加载失败'
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="layout">
    <aside class="sidebar">
      <div class="brand-box">
        <div class="brand-title">EduIntel</div>
        <div class="brand-sub">广州青少儿英语情报平台</div>
      </div>
      <nav class="nav">
        <button
          v-for="item in navItems"
          :key="item.id"
          class="nav-btn"
          :class="{ active: activeTab === item.id }"
          @click="activeTab = item.id"
        >
          <component :is="item.icon" :size="16" />
          <span>{{ item.label }}</span>
        </button>
      </nav>
      <div class="sidebar-foot">
        <div>覆盖城市：广州市（11区）</div>
        <div>监测品牌：新东方 / 星火 / 英孚</div>
      </div>
    </aside>

    <main class="main">
      <header class="topbar">
        <div>
          <h1 class="page-title">{{ navItems.find((n) => n.id === activeTab)?.label }}</h1>
          <div v-if="snapshot" class="page-meta">
            快照生成时间：<span class="mono">{{ snapshot.generated_at_bj }}</span>
          </div>
        </div>
        <button class="btn" @click="toggleTheme">
          <Sun v-if="isDark" :size="15" />
          <Moon v-else :size="15" />
          <span>{{ isDark ? '浅色模式' : '深色模式' }}</span>
        </button>
      </header>

      <div class="content">
        <div v-if="loading" class="panel">正在加载统计快照...</div>
        <div v-else-if="errorMsg" class="panel error-box">{{ errorMsg }}</div>
        <template v-else-if="snapshot">
          <OverviewView v-if="activeTab === 'overview'" :snapshot="snapshot" :is-dark="isDark" />
          <CampusesView v-else-if="activeTab === 'campuses'" :snapshot="snapshot" />
          <ClassesView v-else-if="activeTab === 'classes'" :snapshot="snapshot" />
          <EstimationView v-else-if="activeTab === 'estimation'" :snapshot="snapshot" :is-dark="isDark" />
          <SourcesView v-else-if="activeTab === 'sources'" :snapshot="snapshot" />
        </template>
      </div>
    </main>
  </div>
</template>

<style scoped>
.layout { display: flex; min-height: 100vh; }
.sidebar {
  width: 224px;
  flex-shrink: 0;
  background: var(--bg-sidebar);
  color: var(--text-sidebar);
  display: flex;
  flex-direction: column;
  padding: 18px 12px;
}
.brand-box { padding: 4px 10px 18px; border-bottom: 1px solid rgba(255, 255, 255, 0.08); margin-bottom: 14px; }
.brand-title { font-size: 18px; font-weight: 700; color: #ffffff; letter-spacing: 0.02em; }
.brand-sub { font-size: 11.5px; color: #94a3b8; margin-top: 2px; }
.nav { display: flex; flex-direction: column; gap: 4px; flex: 1; }
.nav-btn {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 12px;
  border-radius: 6px;
  border: none;
  background: transparent;
  color: var(--text-sidebar);
  font-size: 13.5px;
  cursor: pointer;
  text-align: left;
}
.nav-btn:hover { background: var(--bg-sidebar-hover); color: #ffffff; }
.nav-btn.active { background: var(--bg-sidebar-active); color: var(--text-sidebar-active); font-weight: 600; }
.sidebar-foot { font-size: 11px; color: #94a3b8; padding: 12px 10px 0; border-top: 1px solid rgba(255, 255, 255, 0.08); line-height: 1.6; }

.main { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 24px;
  background: var(--bg-surface);
  border-bottom: 1px solid var(--border-subtle);
}
.page-title { margin: 0; font-size: 18px; font-weight: 700; }
.page-meta { font-size: 12px; color: var(--text-muted); margin-top: 2px; }
.content { padding: 20px 24px; max-width: 1400px; width: 100%; }
.error-box { color: var(--accent-red); border-left: 3px solid var(--accent-red); }

@media (max-width: 820px) {
  .layout { flex-direction: column; }
  .sidebar { width: 100%; padding: 12px; }
  .nav { flex-direction: row; flex-wrap: wrap; }
  .sidebar-foot { display: none; }
  .content { padding: 14px; }
}
</style>
