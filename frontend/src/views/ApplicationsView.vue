<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { listJobs, getAtsReport } from '@/api/jobs'
import { listResumeVersions } from '@/api/resume'
import { listApplications, addApplication, updateApplication, deleteApplication, generateCoverLetter, getApplicationPackage } from '@/api/applications'
import { listAnalyses } from '@/api/analyses'
import { listApplicationEvents, addApplicationEvent, deleteApplicationEvent, getFollowUps } from '@/api/interviews'
import type { JobPosting, ResumeVersion, ApplicationRecord, MatchAnalysis, ApplicationEvent, FollowUpItem, AtsReport } from '@/api/types'

const jobs = ref<JobPosting[]>([])
const versions = ref<ResumeVersion[]>([])
const applications = ref<ApplicationRecord[]>([])
const analyses = ref<MatchAnalysis[]>([])
const loading = ref(false)

// 投递事件：面试轮次、跟进提醒、Offer
const events = ref<ApplicationEvent[]>([])
const eventDialog = ref(false)
const eventAppId = ref('')
const eventForm = ref({ event_type: 'interview', note: '', round: 1, next_date: '', salary: '', start_date: '', deadline: '' })
const eventTypes: Record<string, string> = {
  status_change: '状态变更', interview: '面试轮次', follow_up: '跟进提醒', cover_letter: '求职信', note: '备注', offer: 'Offer',
}

const statusLabels: Record<string, string> = {
  planned: '准备投递', submitted: '已投递', written_test: '笔试',
  interview: '面试', offer: 'Offer', closed: '结束',
}
const statusTypes: Record<string, string> = {
  planned: 'info', submitted: '', written_test: 'warning',
  interview: 'warning', offer: 'success', closed: 'info',
}

const newForm = ref({ job_id: '', status: 'planned', resume_version: '', resume_version_id: '', submitted_at: '', notes: '' })

// 自动跟进提醒（对标 Huntr follow-up）
const followUps = ref<FollowUpItem[]>([])
// ATS 关键词缺口报告（对标 Jobscan）
const atsDialog = ref(false)
const atsLoading = ref(false)
const atsReport = ref<AtsReport | null>(null)

async function loadFollowUps() {
  try { followUps.value = await getFollowUps(7) } catch { followUps.value = [] }
}

async function completeFollowUp(eventId: string) {
  await deleteApplicationEvent(eventId)
  ElMessage.success('该跟进已完成')
  await loadFollowUps()
}

async function openAts(jobId: string) {
  atsLoading.value = true
  atsDialog.value = true
  try {
    atsReport.value = await getAtsReport(jobId)
  } catch {
    atsReport.value = null
  } finally { atsLoading.value = false }
}

async function loadAll() {
  try { jobs.value = await listJobs() } catch {}
  try { versions.value = await listResumeVersions() } catch {}
  try { applications.value = await listApplications() } catch {}
  try { analyses.value = await listAnalyses() } catch {}
  await loadFollowUps()
}
onMounted(loadAll)

function getJobName(jobId: string) {
  const j = jobs.value.find(j => j.job_id === jobId)
  return j ? `${j.company} · ${j.title}` : jobId
}

async function handleAdd() {
  if (!newForm.value.job_id) { ElMessage.warning('请选择岗位'); return }
  loading.value = true
  try {
    const latestAnalysis = analyses.value.find(a => a.job_id === newForm.value.job_id)
    await addApplication({
      ...newForm.value,
      analysis_id: latestAnalysis?.analysis_id || '',
    })
    ElMessage.success('投递记录已创建')
    newForm.value = { job_id: '', status: 'planned', resume_version: '', resume_version_id: '', submitted_at: '', notes: '' }
    await loadAll()
  } finally { loading.value = false }
}

async function handleUpdate(id: string, data: Partial<ApplicationRecord>) {
  await updateApplication(id, data)
  await loadAll()
}

async function handleDelete(id: string) {
  await ElMessageBox.confirm('确认删除这条投递记录？', '提示', { type: 'warning' })
  await deleteApplication(id)
  await loadAll()
}

async function handleStatusChange(id: string, status: string) {
  await updateApplication(id, { status })
  await addApplicationEvent(id, { event_type: 'status_change', payload: { status } })
  ElMessage.success('状态已更新')
  await loadAll().then(() => openEvents(id))
}

async function openEvents(applicationId: string) {
  eventAppId.value = applicationId
  events.value = await listApplicationEvents(applicationId)
  eventDialog.value = true
}

async function handleAddEvent() {
  if (!eventAppId.value) return
  const payload: Record<string, unknown> = {}
  if (eventForm.value.event_type === 'interview') payload.round = eventForm.value.round
  if (eventForm.value.event_type === 'follow_up' && eventForm.value.next_date) {
    payload.next_date = eventForm.value.next_date
  }
  if (eventForm.value.event_type === 'offer') {
    if (eventForm.value.salary) payload.salary = eventForm.value.salary
    if (eventForm.value.start_date) payload.start_date = eventForm.value.start_date
    if (eventForm.value.deadline) payload.deadline = eventForm.value.deadline
  }
  await addApplicationEvent(eventAppId.value, {
    event_type: eventForm.value.event_type,
    note: eventForm.value.note,
    payload,
  })
  ElMessage.success('事件已记录')
  eventForm.value = { event_type: 'interview', note: '', round: 1, next_date: '', salary: '', start_date: '', deadline: '' }
  await openEvents(eventAppId.value)
  await loadAll()
}

async function handleDeleteEvent(id: string) {
  await deleteApplicationEvent(id)
  await openEvents(eventAppId.value)
}

// ---- 求职信生成 ----
const letterDialog = ref(false)
const letterLoading = ref(false)
const letterData = ref({ cover_letter: '', followup_email: '' })
const letterAppId = ref('')

async function handleCoverLetter(id: string) {
  letterAppId.value = id
  letterDialog.value = true
  letterLoading.value = true
  try {
    letterData.value = await generateCoverLetter(id)
    ElMessage.success('求职信已生成并记录到事件时间线')
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '生成失败')
    letterDialog.value = false
  } finally { letterLoading.value = false }
}

// ---- 半自动投递包 ----
const packageDialog = ref(false)
const packageLoading = ref(false)
const packageData = ref<{
  job: { company: string; title: string; location: string; source_url: string }
  resume_versions: Array<{ version_id: string; name: string; content: string; updated_at: string }>
  cover_letter: string
  followup_email: string
  letter_source: string
  checklist: Array<{ item: string; done: boolean }>
} | null>(null)

async function openPackage(id: string) {
  packageDialog.value = true
  packageLoading.value = true
  try {
    packageData.value = await getApplicationPackage(id)
  } finally {
    packageLoading.value = false
  }
}

function openJobUrl() {
  if (packageData.value?.job.source_url) {
    window.open(packageData.value.job.source_url, '_blank')
  }
}

async function copyText(text: string) {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制到剪贴板')
  } catch { ElMessage.warning('复制失败，请手动选择文本复制') }
}
</script>

<template>
  <div class="page-header">
    <h2>投递记录</h2>
    <p>跟踪投递状态，关联简历版本</p>
  </div>

  <!-- 新建记录 -->
  <div class="card-section">
    <h3>新建投递记录</h3>
    <el-form label-width="90px" @submit.prevent="handleAdd">
      <el-row :gutter="16">
        <el-col :span="8">
          <el-form-item label="岗位">
            <el-select v-model="newForm.job_id" placeholder="选择岗位" style="width:100%">
              <el-option v-for="j in jobs" :key="j.job_id" :label="`${j.company} · ${j.title}`" :value="j.job_id" />
            </el-select>
          </el-form-item>
        </el-col>
        <el-col :span="4">
          <el-form-item label="状态">
            <el-select v-model="newForm.status" style="width:100%">
              <el-option v-for="(label, key) in statusLabels" :key="key" :label="label" :value="key" />
            </el-select>
          </el-form-item>
        </el-col>
        <el-col :span="6">
          <el-form-item label="简历版本">
            <el-select v-model="newForm.resume_version_id" placeholder="选择版本" style="width:100%" clearable
              @change="(val: string) => { const v = versions.find(v => v.version_id === val); newForm.resume_version = v?.name || '' }">
              <el-option v-for="v in versions" :key="v.version_id" :label="v.name" :value="v.version_id" />
            </el-select>
          </el-form-item>
        </el-col>
        <el-col :span="6">
          <el-form-item label="投递时间">
            <el-date-picker v-model="newForm.submitted_at" type="date" value-format="YYYY-MM-DD" style="width:100%" />
          </el-form-item>
        </el-col>
      </el-row>
      <el-form-item label="备注"><el-input v-model="newForm.notes" /></el-form-item>
      <el-form-item><el-button type="primary" native-type="submit" :loading="loading">创建记录</el-button></el-form-item>
    </el-form>
  </div>

  <!-- 已有记录 -->
  <div class="card-section" v-if="applications.length">
    <h3>投递记录 ({{ applications.length }})</h3>
    <el-table :data="applications" size="small">
      <el-table-column label="岗位" min-width="200">
        <template #default="{ row }">{{ getJobName(row.job_id) }}</template>
      </el-table-column>
      <el-table-column label="状态" width="150">
        <template #default="{ row }">
          <el-select :model-value="row.status" size="small" @change="(v: string) => handleStatusChange(row.application_id, v)">
            <el-option v-for="(label, key) in statusLabels" :key="key" :label="label" :value="key" />
          </el-select>
        </template>
      </el-table-column>
      <el-table-column prop="resume_version" label="简历版本" width="160">
        <template #default="{ row }">{{ row.resume_version || '-' }}</template>
      </el-table-column>
      <el-table-column prop="submitted_at" label="投递时间" width="120" />
      <el-table-column prop="notes" label="备注" show-overflow-tooltip />
      <el-table-column label="操作" width="260" fixed="right">
        <template #default="{ row }">
          <el-button type="primary" size="small" text @click="openEvents(row.application_id)">事件</el-button>
          <el-button type="warning" size="small" text @click="openAts(row.job_id)">ATS</el-button>
          <el-button type="success" size="small" text @click="handleCoverLetter(row.application_id)">求职信</el-button>
          <el-button type="info" size="small" text @click="openPackage(row.application_id)">投递包</el-button>
          <el-button type="danger" size="small" text @click="handleDelete(row.application_id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>

  <!-- 待办跟进提醒 -->
  <div class="card-section" v-if="followUps.length">
    <h3>跟进提醒（{{ followUps.length }}）</h3>
    <div v-for="f in followUps" :key="f.event_id" class="followup-item">
      <el-tag :type="f.overdue ? 'danger' : f.today ? 'warning' : 'info'" size="small">
        {{ f.overdue ? '已逾期' : f.today ? '本周内' : f.due_date }}
      </el-tag>
      <span class="followup-job">{{ f.company }} · {{ f.job_title }}</span>
      <span class="followup-action">{{ f.action }}</span>
      <el-button size="small" text type="primary" @click="completeFollowUp(f.event_id)">标记完成</el-button>
    </div>
  </div>

  <!-- 投递事件弹窗 -->
  <el-dialog v-model="eventDialog" title="投递事件 · 面试轮次与跟进" width="650px">
    <div class="event-form">
      <el-form :inline="true" size="small" label-width="70px">
        <el-form-item label="类型">
          <el-select v-model="eventForm.event_type" style="width:120px">
            <el-option v-for="(label, key) in eventTypes" :key="key" :label="label" :value="key" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="eventForm.event_type === 'interview'" label="轮次">
          <el-input-number v-model="eventForm.round" :min="1" :max="10" />
        </el-form-item>
        <el-form-item v-if="eventForm.event_type === 'follow_up'" label="日期">
          <el-date-picker v-model="eventForm.next_date" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item v-if="eventForm.event_type === 'offer'" label="薪资">
          <el-input v-model="eventForm.salary" placeholder="如：20k×15" style="width:120px" />
        </el-form-item>
        <el-form-item v-if="eventForm.event_type === 'offer'" label="入职">
          <el-date-picker v-model="eventForm.start_date" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item v-if="eventForm.event_type === 'offer'" label="截止">
          <el-date-picker v-model="eventForm.deadline" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="eventForm.note" placeholder="如：一面反馈" style="width:180px" />
        </el-form-item>
        <el-form-item><el-button type="primary" @click="handleAddEvent">添加</el-button></el-form-item>
      </el-form>
    </div>
    <el-timeline v-if="events.length">
      <el-timeline-item v-for="e in events" :key="e.event_id" :timestamp="e.created_at.slice(0, 16)" placement="top">
        <div class="event-item">
          <strong>{{ eventTypes[e.event_type] || e.event_type }}</strong>
          <span v-if="e.payload?.round">· 第 {{ e.payload.round }} 轮</span>
          <span v-if="e.payload?.next_date">· 跟进日期 {{ e.payload.next_date }}</span>
          <span v-if="e.payload?.status">· {{ statusLabels[e.payload.status as string] || e.payload.status }}</span>
          <span v-if="e.payload?.content">· 求职信已生成</span>
          <span v-if="e.note">：{{ e.note }}</span>
          <el-button type="danger" link size="small" @click="handleDeleteEvent(e.event_id)">删除</el-button>
        </div>
      </el-timeline-item>
    </el-timeline>
    <el-empty v-else description="暂无事件记录" :image-size="60" />
  </el-dialog>

  <!-- 求职信生成结果 -->
  <el-dialog v-model="letterDialog" title="AI 求职信" width="680px">
    <div v-if="letterLoading" style="text-align:center;padding:30px">正在基于岗位 JD 与你的履历证据生成求职信...</div>
    <template v-else>
      <h4>求职信</h4>
      <div class="letter-body">{{ letterData.cover_letter }}</div>
      <div style="text-align:right;margin-top:6px">
        <el-button size="small" @click="copyText(letterData.cover_letter)">复制求职信</el-button>
      </div>
      <h4 style="margin-top:18px">跟进邮件草稿（投递 3 天后发送）</h4>
      <div class="letter-body">{{ letterData.followup_email }}</div>
      <div style="text-align:right;margin-top:6px">
        <el-button size="small" @click="copyText(letterData.followup_email)">复制邮件</el-button>
      </div>
    </template>
  </el-dialog>

  <!-- 半自动投递包 -->
  <el-dialog v-model="packageDialog" title="半自动投递包" width="700px">
    <div v-if="packageLoading" style="text-align:center;padding:30px">正在聚合投递材料...</div>
    <template v-else-if="packageData">
      <div class="pkg-job">
        <strong>{{ packageData.job.company }} · {{ packageData.job.title }}</strong>
        <el-button
          v-if="packageData.job.source_url"
          size="small"
          type="primary"
          plain
          style="margin-left:12px"
          @click="openJobUrl"
        >打开投递页</el-button>
      </div>

      <h4>投递清单</h4>
      <ul class="pkg-checklist">
        <li v-for="(c, i) in packageData.checklist" :key="i" :class="{ done: c.done }">
          {{ c.done ? '✅' : '⬜' }} {{ c.item }}
        </li>
      </ul>

      <h4>简历版本（{{ packageData.resume_versions.length }}）</h4>
      <template v-if="packageData.resume_versions.length">
        <div v-for="v in packageData.resume_versions" :key="v.version_id" class="pkg-resume">
          <strong>{{ v.name }}</strong>
          <el-button size="small" text type="primary" @click="copyText(v.content)">复制</el-button>
        </div>
      </template>
      <p v-else class="empty-hint">该岗位还没有定制简历版本，可先到「简历定制」页生成</p>

      <h4>求职信 <el-tag size="small" type="info">{{ packageData.letter_source === 'cached' ? '复用已生成' : '新生成' }}</el-tag></h4>
      <div class="letter-body">{{ packageData.cover_letter }}</div>
      <div style="text-align:right;margin-top:6px">
        <el-button size="small" @click="copyText(packageData.cover_letter)">复制求职信</el-button>
      </div>

      <h4 style="margin-top:18px">跟进邮件草稿</h4>
      <div class="letter-body">{{ packageData.followup_email }}</div>
      <div style="text-align:right;margin-top:6px">
        <el-button size="small" @click="copyText(packageData.followup_email)">复制邮件</el-button>
      </div>
    </template>
  </el-dialog>

  <!-- ATS 关键词缺口报告 -->
  <el-dialog v-model="atsDialog" title="ATS 关键词缺口报告" width="620px">
    <div v-if="atsLoading" style="text-align:center;padding:20px"><el-icon class="is-loading">加载中...</el-icon></div>
    <template v-else-if="atsReport">
      <div class="ats-header">
        <strong>{{ atsReport.company }} · {{ atsReport.title }}</strong>
        <el-tag :type="atsReport.coverage_score >= 0.7 ? 'success' : atsReport.coverage_score >= 0.5 ? 'warning' : 'danger'">
          覆盖率 {{ Math.round(atsReport.coverage_score * 100) }}%（{{ atsReport.matched_keywords.length }}/{{ atsReport.total_keywords }}）
        </el-tag>
      </div>
      <el-progress :percentage="Math.round(atsReport.coverage_score * 100)" :stroke-width="10" style="margin:12px 0" />
      <h4>已命中关键词</h4>
      <div class="ats-tags">
        <el-tag v-for="k in atsReport.matched_keywords" :key="k" type="success" size="small" style="margin:2px">{{ k }}</el-tag>
        <span v-if="!atsReport.matched_keywords.length" class="empty-hint">暂无命中</span>
      </div>
      <h4>缺口关键词</h4>
      <div class="ats-tags">
        <el-tag v-for="k in atsReport.missing_keywords" :key="k" type="danger" size="small" style="margin:2px">{{ k }}</el-tag>
        <span v-if="!atsReport.missing_keywords.length" class="empty-hint">全部命中，覆盖良好</span>
      </div>
      <h4>优化建议</h4>
      <p v-for="(s, i) in atsReport.suggestions" :key="i" class="ats-suggestion">• {{ s }}</p>
    </template>
    <el-empty v-else description="报告生成失败" :image-size="60" />
  </el-dialog>
</template>

<style scoped>
.event-form { background: var(--el-fill-color-light); padding: 10px; border-radius: 6px; margin-bottom: 16px; }
.event-item { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 13px; }
.followup-item { display: flex; align-items: center; gap: 10px; padding: 8px 0; border-bottom: 1px dashed var(--el-border-color-lighter); font-size: 13px; }
.followup-job { font-weight: 500; min-width: 180px; }
.followup-action { color: var(--el-text-color-secondary); flex: 1; }
.ats-header { display: flex; justify-content: space-between; align-items: center; }
.ats-tags { margin-bottom: 8px; }
.ats-suggestion { font-size: 13px; color: var(--el-text-color-regular); margin: 4px 0; }
</style>
<style scoped>
.letter-body {
  white-space: pre-wrap;
  font-size: 13px;
  line-height: 1.7;
  background: var(--el-fill-color-light);
  padding: 12px;
  border-radius: 6px;
  max-height: 260px;
  overflow-y: auto;
}
</style>
<style scoped>
.pkg-job { display: flex; align-items: center; margin-bottom: 6px; }
.pkg-checklist { list-style: none; padding: 0; margin: 6px 0; font-size: 13px; }
.pkg-checklist li { padding: 2px 0; color: var(--el-text-color-secondary); }
.pkg-checklist li.done { color: var(--el-text-color-primary); }
.pkg-resume { display: flex; align-items: center; justify-content: space-between; background: var(--el-fill-color-light); border-radius: 6px; padding: 6px 10px; margin-bottom: 6px; font-size: 13px; }
</style>
