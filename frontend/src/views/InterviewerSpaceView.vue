<template>
  <div class="page-header">
    <h2>面试官空间</h2>
    <p class="hint">管理候选人、组织结构化面试、维护题库——与候选人空间数据隔离</p>
  </div>

  <!-- 口令门禁 -->
  <div v-if="!verified" class="card-section gate-card">
    <h3>请输入面试官口令</h3>
    <div class="gate-row">
      <el-input
        v-model="passcode"
        type="password"
        placeholder="面试官口令"
        show-password
        @keyup.enter="handleAuth"
      />
      <el-button type="primary" :loading="authLoading" @click="handleAuth">进入空间</el-button>
    </div>
    <p class="hint">默认口令 interviewer2026，可通过后端环境变量 INTERVIEWER_PASSCODE 修改</p>
  </div>

  <template v-else>
    <!-- 概览统计 -->
    <div class="stats-row">
      <div class="stat-card">
        <span class="stat-value">{{ overview?.official_sessions.length ?? 0 }}</span>
        <span class="stat-label">官方面试</span>
      </div>
      <div class="stat-card">
        <span class="stat-value">{{ overview?.practice_sessions.length ?? 0 }}</span>
        <span class="stat-label">候选人练习</span>
      </div>
      <div class="stat-card">
        <span class="stat-value">{{ overview?.question_stats.total ?? 0 }}</span>
        <span class="stat-label">题库总量</span>
      </div>
    </div>

    <!-- 创建结构化面试 -->
    <div class="card-section">
      <h3>发起结构化面试</h3>
      <el-form inline>
        <el-form-item label="候选人">
          <el-input v-model="sessionForm.candidate_name" placeholder="候选人姓名" style="width: 140px" />
        </el-form-item>
        <el-form-item label="目标岗位">
          <el-input v-model="sessionForm.target_role" placeholder="如 AI 工程师" style="width: 160px" />
        </el-form-item>
        <el-form-item label="类型">
          <el-select v-model="sessionForm.interview_type" style="width: 110px">
            <el-option v-for="(label, key) in typeLabels" :key="key" :label="label" :value="key" />
          </el-select>
        </el-form-item>
        <el-form-item label="题数">
          <el-input-number v-model="sessionForm.count" :min="1" :max="10" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="creating" @click="handleCreateSession">创建会话</el-button>
        </el-form-item>
      </el-form>
      <p class="hint">不指定题目时：优先从题库抽取，不足部分由 AI 按岗位与类型生成补充</p>
    </div>

    <!-- 官方面试列表 -->
    <div class="card-section">
      <h3>官方面试（{{ officialSessions.length }}）</h3>
      <el-table :data="officialSessions" v-if="officialSessions.length" size="default">
        <el-table-column prop="candidate_name" label="候选人" width="110" />
        <el-table-column prop="target_role" label="目标岗位" min-width="140">
          <template #default="{ row }">{{ row.target_role || '—' }}</template>
        </el-table-column>
        <el-table-column label="类型" width="100">
          <template #default="{ row }">
            <el-tag size="small" type="info">{{ typeLabels[row.interview_type] || row.interview_type }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'completed' ? 'success' : 'warning'">
              {{ statusLabels[row.status] || row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="人工均分" width="90">
          <template #default="{ row }">
            <span :class="scoreClass(row.total_score)">{{ row.total_score != null ? row.total_score : '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="180" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" size="small" text @click="openSession(row.interview_id)">面试</el-button>
            <el-button size="small" text @click="openReport(row.interview_id)">报告</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-else description="还没有官方面试，用上方表单发起一场" :image-size="60" />
    </div>

    <!-- 候选人自主练习 -->
    <div class="card-section">
      <h3>候选人自主练习（{{ practiceSessions.length }}）</h3>
      <el-table :data="practiceSessions" v-if="practiceSessions.length" size="small">
        <el-table-column prop="target_role" label="目标岗位" min-width="140">
          <template #default="{ row }">{{ row.target_role || '—' }}</template>
        </el-table-column>
        <el-table-column label="类型" width="100">
          <template #default="{ row }">
            <el-tag size="small" type="info">{{ typeLabels[row.interview_type] || row.interview_type }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="AI 综合分" width="90">
          <template #default="{ row }">
            <span :class="scoreClass(row.total_score)">{{ row.total_score != null ? row.total_score : '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="updated_at" label="最近活动" width="170" />
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button size="small" text @click="openReport(row.interview_id)">报告</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-else description="候选人还没有自主练习记录" :image-size="60" />
    </div>

    <!-- 会话工作台（抽屉） -->
    <el-drawer v-model="sessionVisible" size="640px" :title="sessionDrawerTitle">
      <template v-if="activeSession">
        <div class="session-info">
          <el-tag>{{ typeLabels[activeSession.interview_type] || activeSession.interview_type }}</el-tag>
          <el-tag type="info">{{ activeSession.candidate_name || '未命名候选人' }}</el-tag>
          <el-tag v-if="activeSession.total_score != null" :type="activeSession.total_score >= 7 ? 'success' : 'warning'">
            人工均分 {{ activeSession.total_score }}
          </el-tag>
        </div>

        <div class="turn-list">
          <div v-for="turn in activeSession.turns" :key="turn.turn_id" class="turn-item">
            <div class="turn-q">
              <span class="turn-index">Q{{ turn.step_index + 1 }}</span>{{ turn.question }}
            </div>
            <div class="turn-a" v-if="turn.answer">{{ turn.answer }}</div>
            <div class="turn-score">
              <template v-if="turn.scores.interviewer != null">
                <el-tag size="small" :type="turn.scores.interviewer >= 7 ? 'success' : 'warning'">
                  人工 {{ turn.scores.interviewer }}
                </el-tag>
                <span v-if="turn.feedback" class="hint">{{ turn.feedback }}</span>
              </template>
              <template v-else>
                <el-input-number v-model="turnScores[turn.turn_id]" :min="0" :max="10" :step="0.5" size="small" style="width: 110px" />
                <el-input v-model="turnNotes[turn.turn_id]" size="small" placeholder="评语（可选）" style="width: 200px" />
                <el-button type="primary" size="small" @click="handleScore(turn)">打分</el-button>
                <el-button
                  size="small"
                  :loading="aiLoading[turn.turn_id]"
                  @click="handleAiAssist(turn)"
                >AI 参考</el-button>
                <div v-if="aiResults[turn.turn_id]" class="ai-assist">
                  <span>AI 参考分：{{ aiResults[turn.turn_id].overall }}</span>
                  <span v-if="aiResults[turn.turn_id].feedback" class="hint">{{ aiResults[turn.turn_id].feedback }}</span>
                </div>
              </template>
            </div>
          </div>
          <el-empty v-if="!activeSession.turns.length" description="还没有问答记录" :image-size="60" />
        </div>

        <!-- 新增问答 -->
        <div class="card-section new-turn">
          <h3>记录问答</h3>
          <el-input v-model="turnForm.question" placeholder="面试官问题" class="mb8" />
          <el-input v-model="turnForm.answer" type="textarea" :rows="3" placeholder="候选人回答" class="mb8" />
          <div class="new-turn-actions">
            <el-input-number v-model="turnForm.score" :min="0" :max="10" :step="0.5" size="small" style="width: 130px" />
            <el-button type="primary" :loading="addingTurn" @click="handleAddTurn">记录</el-button>
          </div>
        </div>

        <el-button
          v-if="activeSession.status !== 'completed'"
          type="warning"
          class="complete-btn"
          :loading="completing"
          @click="handleComplete"
        >结束面试并生成报告</el-button>
      </template>
    </el-drawer>

    <!-- 报告弹窗 -->
    <el-dialog v-model="reportVisible" title="面试报告" width="560px">
      <pre v-if="reportData" class="report-pre">{{ reportData }}</pre>
    </el-dialog>
  </template>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  interviewerAddQuestion,
  interviewerAddTurn,
  interviewerAiEvaluate,
  interviewerAuth,
  interviewerCompleteSession,
  interviewerCreateSession,
  interviewerInterviewDetail,
  isInterviewerVerified,
  interviewerOverview,
  interviewerScoreTurn,
  type InterviewerOverview,
  type InterviewerSession,
  type InterviewerTurn,
} from '@/api/interviewer'

const verified = ref(isInterviewerVerified())
const passcode = ref('')
const authLoading = ref(false)
const overview = ref<InterviewerOverview | null>(null)

const typeLabels: Record<string, string> = {
  technical: '技术面', behavioral: '行为面', project: '项目深挖',
  scenario: '情景面', hr: 'HR 面', english: '英文面', mixed: '综合面试',
}
const statusLabels: Record<string, string> = { in_progress: '进行中', completed: '已完成' }

function scoreClass(score: number | null): string {
  return score != null && score >= 7 ? 'score-high' : ''
}

const officialSessions = computed(() => overview.value?.official_sessions ?? [])
const practiceSessions = computed(() => overview.value?.practice_sessions ?? [])

async function loadOverview() {
  overview.value = await interviewerOverview()
}

onMounted(() => {
  // 已验证口令时（token 仍在 localStorage），直接加载概览
  if (verified.value) loadOverview()
})

async function handleAuth() {
  if (!passcode.value) return
  authLoading.value = true
  try {
    await interviewerAuth(passcode.value)
    verified.value = true
    await loadOverview()
  } finally {
    authLoading.value = false
  }
}

// ---- 发起会话 ----
const sessionForm = ref({ candidate_name: '', target_role: '', interview_type: 'mixed', count: 5 })
const creating = ref(false)

async function handleCreateSession() {
  creating.value = true
  try {
    await interviewerCreateSession(sessionForm.value)
    ElMessage.success('会话已创建')
    await loadOverview()
  } finally {
    creating.value = false
  }
}

// ---- 会话工作台 ----
const sessionVisible = ref(false)
const activeSession = ref<(InterviewerSession & { turns: InterviewerTurn[] }) | null>(null)
const turnScores = ref<Record<string, number>>({})
const turnNotes = ref<Record<string, string>>({})
const aiLoading = ref<Record<string, boolean>>({})
const aiResults = ref<Record<string, { overall: string; feedback: string }>>({})
const addingTurn = ref(false)
const completing = ref(false)
const turnForm = ref({ question: '', answer: '', score: 7 })

const sessionDrawerTitle = computed(() =>
  activeSession.value
    ? `面试工作台 · ${activeSession.value.candidate_name || '未命名候选人'}`
    : '面试工作台'
)

async function openSession(id: string) {
  activeSession.value = await interviewerInterviewDetail(id)
  sessionVisible.value = true
}

async function handleScore(turn: InterviewerTurn) {
  const score = turnScores.value[turn.turn_id]
  if (score == null) {
    ElMessage.warning('请先输入分数')
    return
  }
  const res = await interviewerScoreTurn(activeSession.value!.interview_id, turn.turn_id, {
    score,
    note: turnNotes.value[turn.turn_id] || '',
  })
  turn.scores.interviewer = score
  if (turnNotes.value[turn.turn_id]) turn.feedback = turnNotes.value[turn.turn_id]
  if (activeSession.value) activeSession.value.total_score = res.session_total
  ElMessage.success(`已打分，会话均分 ${res.session_total}`)
}

async function handleAiAssist(turn: InterviewerTurn) {
  aiLoading.value[turn.turn_id] = true
  try {
    const res = await interviewerAiEvaluate({
      role: activeSession.value?.target_role,
      question: turn.question,
      answer: turn.answer || '（未记录回答）',
    })
    const s = res.scores as Record<string, number>
    aiResults.value[turn.turn_id] = {
      overall: Object.values(s).length
        ? (Object.values(s).reduce((a, b) => a + b, 0) / Object.values(s).length).toFixed(1)
        : '—',
      feedback: res.feedback,
    }
  } finally {
    aiLoading.value[turn.turn_id] = false
  }
}

async function handleAddTurn() {
  if (!turnForm.value.question.trim()) {
    ElMessage.warning('请输入问题')
    return
  }
  addingTurn.value = true
  try {
    await interviewerAddTurn(activeSession.value!.interview_id, {
      question: turnForm.value.question,
      answer: turnForm.value.answer,
      interviewer_score: turnForm.value.score,
    })
    turnForm.value = { question: '', answer: '', score: 7 }
    activeSession.value = await interviewerInterviewDetail(activeSession.value!.interview_id)
  } finally {
    addingTurn.value = false
  }
}

async function handleComplete() {
  completing.value = true
  try {
    const done = await interviewerCompleteSession(activeSession.value!.interview_id)
    activeSession.value = { ...activeSession.value!, ...done, turns: activeSession.value!.turns }
    ElMessage.success('面试已结束，报告已生成')
    await loadOverview()
  } finally {
    completing.value = false
  }
}

// ---- 报告 ----
const reportVisible = ref(false)
const reportData = ref('')

async function openReport(id: string) {
  const detail = await interviewerInterviewDetail(id)
  reportData.value = detail.summary
    ? JSON.stringify({ summary: detail.summary, report: detail.report }, null, 2)
    : detail.report && Object.keys(detail.report).length
      ? JSON.stringify(detail.report, null, 2)
      : '该会话还没有报告。'
  reportVisible.value = true
}

void interviewerAddQuestion // 保留引用避免 tree-shake（题库管理走面试题库页）
</script>

<style scoped>
.gate-card { max-width: 460px; }
.gate-row { display: flex; gap: 8px; margin: 10px 0 6px; }
.stats-row { display: flex; gap: 12px; margin-bottom: 16px; }
.stat-card {
  flex: 1;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 12px;
  padding: 14px 18px;
  display: flex;
  flex-direction: column;
}
.stat-value { font-size: 22px; font-weight: 700; color: var(--el-color-primary); font-variant-numeric: tabular-nums; }
.stat-label { font-size: 12px; color: var(--el-text-color-secondary); }
.session-info { display: flex; gap: 8px; margin-bottom: 14px; }
.turn-list { display: flex; flex-direction: column; gap: 12px; }
.turn-item { border: 1px solid var(--el-border-color-lighter); border-radius: 10px; padding: 12px; }
.turn-q { font-weight: 600; margin-bottom: 6px; }
.turn-index { color: var(--el-color-primary); margin-right: 6px; }
.turn-a { font-size: 13px; color: var(--el-text-color-regular); margin-bottom: 8px; white-space: pre-wrap; }
.turn-score { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.ai-assist { display: flex; gap: 8px; width: 100%; margin-top: 6px; }
.new-turn { margin-top: 16px; }
.mb8 { margin-bottom: 8px; }
.new-turn-actions { display: flex; gap: 8px; }
.complete-btn { margin-top: 16px; width: 100%; }
.report-pre { font-size: 12px; line-height: 1.6; white-space: pre-wrap; background: var(--el-fill-color-light); padding: 12px; border-radius: 8px; max-height: 420px; overflow-y: auto; }
.score-high { color: var(--el-color-success); font-weight: 600; }
</style>
