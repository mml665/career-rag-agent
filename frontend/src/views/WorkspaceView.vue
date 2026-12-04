<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import {
  getKanban, getCalendar, getOffers, getDashboard,
  exportData, exportApplicationsCsv, importData,
} from '@/api/interviews'

const tab = ref('kanban')
const loading = ref(false)

const kanban = ref<Record<string, unknown>>({})
const calendar = ref<Array<Record<string, unknown>>>([])
const offers = ref<Array<Record<string, unknown>>>([])
const dashboard = ref<Record<string, unknown>>({})

const statusLabels: Record<string, string> = {
  planned: '准备投递', submitted: '已投递', written_test: '笔试',
  interview: '面试', offer: 'Offer', closed: '结束',
}
const statusColors: Record<string, string> = {
  planned: '#909399', submitted: '#409EFF', written_test: '#E6A23C',
  interview: '#D85A30', offer: '#67C23A', closed: '#A8ABB2',
}

async function loadAll() {
  loading.value = true
  try {
    const [k, c, o, d] = await Promise.all([
      getKanban(), getCalendar(), getOffers(), getDashboard(),
    ])
    kanban.value = k as unknown as Record<string, unknown>
    calendar.value = c.events
    offers.value = o.offers
    dashboard.value = d as unknown as Record<string, unknown>
  } finally { loading.value = false }
}
onMounted(loadAll)

function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  URL.revokeObjectURL(url)
}

async function handleExport() {
  const res = await exportData()
  download(res.data as unknown as Blob, 'career-agent-export.json')
  ElMessage.success('已导出全部数据')
}

async function handleExportCsv() {
  const res = await exportApplicationsCsv()
  download(res.data as unknown as Blob, 'applications.csv')
  ElMessage.success('已导出投递 CSV')
}

async function handleImport(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  loading.value = true
  try {
    const res = await importData(file)
    const count = Object.values(res.imported || {}).reduce((a, b) => a + b, 0)
    ElMessage.success(`导入完成，新增/更新 ${count} 条记录`)
    await loadAll()
  } finally {
    loading.value = false
    input.value = ''
  }
}

function columns(): Array<{ key: string; cards: Array<Record<string, unknown>> }> {
  const raw = (kanban.value.columns || {}) as Record<string, Array<Record<string, unknown>>>
  return Object.entries(raw).map(([key, cards]) => ({ key, cards }))
}

function overdue(): Array<Record<string, unknown>> {
  return (kanban.value.overdue || []) as Array<Record<string, unknown>>
}

function summary(): Record<string, unknown> {
  return (dashboard.value.summary || {}) as Record<string, unknown>
}

function funnel(): Array<{ key: string; value: number }> {
  return Object.entries((dashboard.value.funnel || {}) as Record<string, number>)
    .map(([key, value]) => ({ key, value }))
}

function trend(): Array<{ date: string; count: number }> {
  return (dashboard.value.trend || []) as Array<{ date: string; count: number }>
}

function groupCalendar(): Array<{ date: string; items: Array<Record<string, unknown>> }> {
  const map = new Map<string, Array<Record<string, unknown>>>()
  for (const ev of calendar.value) {
    const date = String(ev.date || '')
    if (!map.has(date)) map.set(date, [])
    map.get(date)!.push(ev)
  }
  return Array.from(map.entries()).map(([date, items]) => ({ date, items }))
}
</script>

<template>
  <div class="page-header">
    <h2>求职工作台</h2>
    <p>投递看板、日历、Offer 对比与数据洞察</p>
  </div>

  <div class="toolbar">
    <el-button size="small" :loading="loading" @click="handleExport">导出全部 JSON</el-button>
    <el-button size="small" :loading="loading" @click="handleExportCsv">导出投递 CSV</el-button>
    <label class="import-label">
      导入 JSON
      <input type="file" accept="application/json,.json" @change="handleImport" />
    </label>
  </div>

  <el-tabs v-model="tab" v-loading="loading">
    <!-- 看板 -->
    <el-tab-pane label="投递看板" name="kanban">
      <div v-if="overdue().length" class="overdue-box">
        <strong>逾期未跟进（{{ overdue().length }}）：</strong>
        <span v-for="item in overdue()" :key="String(item.application_id)" class="overdue-item">
          {{ item.company }} · {{ item.title }}（{{ item.days_since_submitted }} 天）
        </span>
      </div>
      <div class="kanban-board">
        <div v-for="col in columns()" :key="col.key" class="kanban-col">
          <div class="kanban-head" :style="{ borderTopColor: statusColors[col.key] || '#909399' }">
            {{ statusLabels[col.key] || col.key }} <span class="count">{{ col.cards.length }}</span>
          </div>
          <div v-for="card in col.cards" :key="String(card.application_id)" class="kanban-card">
            <div class="card-company">{{ card.company }}</div>
            <div class="card-title">{{ card.title }}</div>
            <div class="card-meta">
              <el-tag v-if="card.score != null" size="small" type="success">匹配 {{ card.score }}</el-tag>
              <span v-if="card.days_since_submitted != null" class="days">{{ card.days_since_submitted }} 天</span>
            </div>
          </div>
          <div v-if="!col.cards.length" class="col-empty">暂无</div>
        </div>
      </div>
    </el-tab-pane>

    <!-- 日历 -->
    <el-tab-pane label="日历" name="calendar">
      <div v-if="!groupCalendar().length" class="empty-text">暂无日程事件</div>
      <div v-for="group in groupCalendar()" :key="group.date" class="calendar-day">
        <div class="calendar-date">{{ group.date }}</div>
        <div v-for="(ev, idx) in group.items" :key="idx" class="calendar-event">
          <el-tag size="small" :type="ev.type === 'offer' ? 'success' : ev.type === 'interview' ? 'warning' : ''">
            {{ ev.type }}
          </el-tag>
          <span>{{ ev.title }}</span>
          <span v-if="ev.note" class="cal-note">{{ ev.note }}</span>
        </div>
      </div>
    </el-tab-pane>

    <!-- Offer 对比 -->
    <el-tab-pane label="Offer 对比" name="offers">
      <el-table :data="offers" v-if="offers.length" stripe>
        <el-table-column prop="company" label="公司" />
        <el-table-column prop="title" label="岗位" />
        <el-table-column prop="location" label="地点" />
        <el-table-column prop="salary" label="薪资"><template #default="{ row }">{{ row.salary || '-' }}</template></el-table-column>
        <el-table-column prop="start_date" label="入职日期"><template #default="{ row }">{{ row.start_date || '-' }}</template></el-table-column>
        <el-table-column prop="deadline" label="回复截止"><template #default="{ row }">{{ row.deadline || '-' }}</template></el-table-column>
        <el-table-column prop="note" label="备注" show-overflow-tooltip />
      </el-table>
      <el-empty v-else description="暂无 Offer 记录，可在投递事件中类型选 Offer 并填写薪资等信息" />
    </el-tab-pane>

    <!-- 数据看板 -->
    <el-tab-pane label="数据看板" name="dashboard">
      <div class="stat-grid">
        <div class="stat-card"><span>岗位数</span><strong>{{ summary().jobs || 0 }}</strong></div>
        <div class="stat-card"><span>投递数</span><strong>{{ summary().applications || 0 }}</strong></div>
        <div class="stat-card"><span>分析数</span><strong>{{ summary().analyses || 0 }}</strong></div>
        <div class="stat-card"><span>模拟面试</span><strong>{{ summary().interviews || 0 }}</strong></div>
        <div class="stat-card"><span>平均匹配分</span><strong>{{ summary().avg_match_score || 0 }}</strong></div>
        <div class="stat-card"><span>平均面试分</span><strong>{{ summary().avg_interview_score ?? '-' }}</strong></div>
        <div class="stat-card"><span>反馈采纳率</span><strong>{{ summary().feedback_adoption_rate != null ? summary().feedback_adoption_rate + '%' : '-' }}</strong></div>
        <div class="stat-card"><span>Agent 成功率</span><strong>{{ dashboard.agent_success_rate != null ? dashboard.agent_success_rate + '%' : '-' }}</strong></div>
      </div>

      <div class="chart-row">
        <div class="chart-card">
          <h3>投递漏斗</h3>
          <div v-for="item in funnel()" :key="item.key" class="funnel-row">
            <span class="funnel-label">{{ statusLabels[item.key] || item.key }}</span>
            <el-progress :percentage="funnel().length ? Math.round(item.value / Math.max(...funnel().map(x => x.value)) * 100) : 0" :stroke-width="14" />
            <span class="funnel-count">{{ item.value }}</span>
          </div>
          <el-empty v-if="!funnel().length" description="暂无投递数据" :image-size="50" />
        </div>
        <div class="chart-card">
          <h3>投递趋势（近 30 天）</h3>
          <div class="trend-chart">
            <div v-for="point in trend()" :key="point.date" class="trend-bar-wrap" :title="`${point.date}: ${point.count}`">
              <div class="trend-bar" :style="{ height: Math.max(4, point.count * 18) + 'px' }"></div>
              <span class="trend-date">{{ point.date.slice(5) }}</span>
            </div>
            <div v-if="!trend().length" class="empty-text">暂无数据</div>
          </div>
        </div>
      </div>
    </el-tab-pane>
  </el-tabs>
</template>

<style scoped>
.toolbar { display: flex; gap: 8px; align-items: center; margin-bottom: 14px; }
.import-label { display: inline-flex; align-items: center; padding: 5px 12px; font-size: 12px; border: 1px solid var(--el-border-color); border-radius: 4px; cursor: pointer; }
.import-label input { display: none; }
.overdue-box { background: var(--el-color-danger-light-9); padding: 10px 12px; border-radius: 6px; margin-bottom: 14px; font-size: 13px; }
.overdue-item { margin-left: 10px; }
.kanban-board { display: flex; gap: 12px; overflow-x: auto; padding-bottom: 8px; }
.kanban-col { min-width: 190px; flex: 1; background: var(--el-fill-color-light); border-radius: 8px; padding: 8px; }
.kanban-head { border-top: 3px solid; padding: 6px 4px 10px; font-weight: 500; font-size: 13px; }
.count { color: var(--el-text-color-secondary); }
.kanban-card { background: var(--el-bg-color); border-radius: 6px; padding: 10px; margin-bottom: 8px; border: 1px solid var(--el-border-color-lighter); }
.card-company { font-size: 12px; color: var(--el-text-color-secondary); }
.card-title { font-weight: 500; margin: 2px 0 6px; font-size: 13px; }
.card-meta { display: flex; gap: 8px; align-items: center; }
.days { font-size: 11px; color: var(--el-text-color-secondary); }
.col-empty { font-size: 12px; color: var(--el-text-color-tertiary); padding: 12px 4px; }
.calendar-day { margin-bottom: 14px; }
.calendar-date { font-weight: 500; font-size: 13px; margin-bottom: 6px; }
.calendar-event { display: flex; gap: 8px; align-items: center; padding: 5px 8px; font-size: 13px; }
.cal-note { color: var(--el-text-color-secondary); }
.stat-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 18px; }
.stat-card { background: var(--el-fill-color-light); border-radius: 8px; padding: 14px; display: flex; flex-direction: column; gap: 6px; }
.stat-card span { font-size: 12px; color: var(--el-text-color-secondary); }
.stat-card strong { font-size: 22px; }
.chart-row { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.chart-card { background: var(--el-fill-color-light); border-radius: 8px; padding: 16px; }
.chart-card h3 { margin: 0 0 14px; font-size: 14px; font-weight: 500; }
.funnel-row { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }
.funnel-label { width: 70px; font-size: 12px; }
.funnel-count { width: 28px; font-size: 12px; }
.trend-chart { display: flex; align-items: flex-end; gap: 4px; height: 160px; overflow-x: auto; }
.trend-bar-wrap { display: flex; flex-direction: column; align-items: center; justify-content: flex-end; height: 100%; min-width: 22px; }
.trend-bar { width: 16px; background: var(--el-color-primary); border-radius: 3px 3px 0 0; }
.trend-date { font-size: 10px; color: var(--el-text-color-secondary); margin-top: 4px; white-space: nowrap; }
.empty-text { font-size: 13px; color: var(--el-text-color-secondary); padding: 20px; }
</style>
