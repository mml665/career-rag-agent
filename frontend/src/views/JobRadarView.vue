<template>
  <div class="page-header">
    <h2>岗位雷达</h2>
    <p class="hint">
      聚合开放数据源（RemoteOK / We Work Remotely / V2EX 招聘）的岗位，按关键词订阅过滤；
      国内站点反爬严格，请继续用「岗位库-快速导入」贴链接解析
    </p>
  </div>

  <!-- 订阅设置 -->
  <div class="card-section">
    <h3>订阅设置</h3>
    <div class="settings-row">
      <el-select
        v-model="keywords"
        multiple
        filterable
        allow-create
        default-first-option
        placeholder="输入关键词后回车，如 python、rag、ai"
        style="flex: 1"
      >
      </el-select>
      <el-button type="primary" :loading="savingSettings" @click="saveSettings">保存</el-button>
    </div>
    <div class="source-switches">
      <el-switch
        v-for="src in sources"
        :key="src.key"
        v-model="sourceSwitch[src.key]"
        :active-text="src.label"
        style="margin-right: 16px"
      />
    </div>
    <div class="refresh-row">
      <el-button type="primary" plain :loading="refreshing" @click="handleRefresh">
        立即抓取
      </el-button>
      <span v-if="lastRefresh" class="hint">{{ lastRefresh }}</span>
    </div>
  </div>

  <!-- 雷达池 -->
  <div class="card-section">
    <div class="list-header">
      <h3>雷达池（{{ items.length }}）</h3>
      <el-input
        v-model="filterKeyword"
        placeholder="本地过滤标题/公司"
        clearable
        style="width: 220px"
      />
    </div>
    <el-table v-if="items.length" :data="filteredItems" size="default">
      <el-table-column label="来源" width="120">
        <template #default="{ row }">
          <el-tag size="small" type="info">{{ sourceLabels[row.source] || row.source }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="title" label="职位" min-width="200" show-overflow-tooltip />
      <el-table-column prop="company" label="公司" min-width="140" show-overflow-tooltip />
      <el-table-column prop="posted_at" label="发布时间" width="150" show-overflow-tooltip />
      <el-table-column label="操作" width="210" fixed="right">
        <template #default="{ row }">
          <el-button type="primary" size="small" text :disabled="row.status === 'imported'" @click="handleImport(row)">
            {{ row.status === 'imported' ? '已入库' : '入岗位库' }}
          </el-button>
          <el-button size="small" text @click="openUrl(row.url)">原链接</el-button>
          <el-button type="danger" size="small" text @click="handleIgnore(row.id)">忽略</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-empty v-else description="雷达池为空，点击「立即抓取」试试" :image-size="70" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  radarImportJob,
  radarIgnoreJob,
  radarJobs,
  radarRefresh,
  radarSettings,
  radarSources,
  radarUpdateSettings,
  type RadarItem,
} from '@/api/radar'

const sources = ref<Array<{ key: string; label: string; url: string }>>([])
const sourceSwitch = ref<Record<string, boolean>>({})
const keywords = ref<string[]>([])
const savingSettings = ref(false)
const refreshing = ref(false)
const lastRefresh = ref('')
const items = ref<RadarItem[]>([])
const filterKeyword = ref('')

const sourceLabels: Record<string, string> = {
  remoteok: 'RemoteOK',
  weworkremotely: 'We Work Remotely',
  v2ex: 'V2EX 招聘',
}

const filteredItems = computed(() => {
  if (!filterKeyword.value) return items.value
  const kw = filterKeyword.value.toLowerCase()
  return items.value.filter(
    (i) => i.title.toLowerCase().includes(kw) || (i.company || '').toLowerCase().includes(kw)
  )
})

async function loadAll() {
  sources.value = await radarSources()
  const settings = await radarSettings()
  keywords.value = settings.keywords
  sourceSwitch.value = { ...settings.sources }
  await loadItems()
}

async function loadItems() {
  items.value = (await radarJobs()).items
}

async function saveSettings() {
  savingSettings.value = true
  try {
    await radarUpdateSettings({ keywords: keywords.value, sources: sourceSwitch.value })
    ElMessage.success('订阅设置已保存')
  } finally {
    savingSettings.value = false
  }
}

async function handleRefresh() {
  refreshing.value = true
  try {
    const res = await radarRefresh()
    if (res.errors.length) {
      ElMessage.warning(`抓到 ${res.added} 条新岗位；部分源失败：${res.errors.join('；')}`)
    } else {
      ElMessage.success(`抓取完成：${res.fetched} 条匹配，新增 ${res.added} 条`)
    }
    lastRefresh.value = `上次抓取：新增 ${res.added} 条`
    await loadItems()
  } finally {
    refreshing.value = false
  }
}

async function handleImport(row: RadarItem) {
  await radarImportJob(row.id)
  ElMessage.success(`「${row.title}」已入岗位库`)
  await loadItems()
}

async function handleIgnore(id: string) {
  await radarIgnoreJob(id)
  await loadItems()
}

function openUrl(url: string) {
  if (url) window.open(url, '_blank')
}

onMounted(loadAll)
</script>

<style scoped>
.settings-row { display: flex; gap: 8px; margin-bottom: 10px; }
.source-switches { margin-bottom: 12px; }
.refresh-row { display: flex; align-items: center; gap: 12px; }
.list-header { display: flex; justify-content: space-between; align-items: center; }
</style>
