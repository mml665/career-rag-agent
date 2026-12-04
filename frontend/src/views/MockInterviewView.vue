<script setup lang="ts">
import { ref, onMounted, nextTick } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  listMockInterviews,
  createMockInterview,
  getMockInterview,
  getMockInterviewTurns,
  answerMockInterview,
  deleteMockInterview,
  voiceSpeak,
  voiceAnswerMock,
} from '@/api/interviews'
import { getInterviewStats } from '@/api/interviews'
import { listJobs } from '@/api/jobs'
import type { MockInterview, InterviewTurn, InterviewReport, JobPosting, InterviewStats } from '@/api/types'

const interviews = ref<MockInterview[]>([])
const jobs = ref<JobPosting[]>([])
const loading = ref(false)
const stats = ref<InterviewStats | null>(null)

const dimLabels: Record<string, string> = {
  content: '内容质量', logic: '逻辑表达', evidence: '证据支撑', relevance: '岗位相关性',
}

const createForm = ref({ job_id: '', target_role: '', interview_type: 'mixed', difficulty: 'mixed', count: 3 })
const active = ref<MockInterview | null>(null)
const turns = ref<InterviewTurn[]>([])
const currentQuestion = ref('')
const answerText = ref('')
const currentFollowup = ref('')
const showReport = ref(false)
const report = ref<InterviewReport | null>(null)
const submitting = ref(false)
const chatBox = ref<HTMLElement | null>(null)

// 语音模式
const voiceMode = ref(false)
const recording = ref(false)
const lastTranscript = ref('')
const audioSupported = typeof window !== 'undefined' && !!navigator.mediaDevices?.getUserMedia
let mediaRecorder: MediaRecorder | null = null
let audioChunks: Blob[] = []

/** 把录音 blob（webm/opus 等）解码重采样为 16kHz 单声道 WAV，供后端 ASR 模型使用 */
async function blobToWavBase64(blob: Blob): Promise<string> {
  const arrayBuffer = await blob.arrayBuffer()
  const ctx = new (window.AudioContext || (window as any).webkitAudioContext)()
  try {
    const decoded = await ctx.decodeAudioData(arrayBuffer)
    // 任意声道混为单声道，重采样到 16kHz
    const targetRate = 16000
    const frames = Math.ceil((decoded.duration * decoded.sampleRate))
    const channelData = decoded.getChannelData(0)
    const ratio = decoded.sampleRate / targetRate
    const outFrames = Math.ceil(frames / ratio)
    const pcm = new Int16Array(outFrames)
    for (let i = 0; i < outFrames; i++) {
      const srcIdx = Math.min(Math.floor(i * ratio), frames - 1)
      const v = Math.max(-1, Math.min(1, channelData[srcIdx]))
      pcm[i] = v < 0 ? v * 0x8000 : v * 0x7fff
    }
    // 拼 WAV 头
    const buf = new ArrayBuffer(44 + pcm.length * 2)
    const view = new DataView(buf)
    const writeStr = (offset: number, s: string) => { for (let i = 0; i < s.length; i++) view.setUint8(offset + i, s.charCodeAt(i)) }
    writeStr(0, 'RIFF'); view.setUint32(4, 36 + pcm.length * 2, true); writeStr(8, 'WAVE')
    writeStr(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true)
    view.setUint32(24, targetRate, true); view.setUint32(28, targetRate * 2, true)
    view.setUint16(32, 2, true); view.setUint16(34, 16, true)
    writeStr(36, 'data'); view.setUint32(40, pcm.length * 2, true)
    new Int16Array(buf, 44).set(pcm)
    // 分块转 Base64，避免大数组 spread 栈溢出
    const bytes = new Uint8Array(buf)
    let bin = ''
    const step = 0x8000
    for (let i = 0; i < bytes.length; i += step) {
      bin += String.fromCharCode(...bytes.subarray(i, i + step))
    }
    return btoa(bin)
  } finally { ctx.close() }
}

function playAudio(base64: string) {
  if (!base64) return
  try {
    const bytes = atob(base64)
    const arr = new Uint8Array(bytes.length)
    for (let i = 0; i < bytes.length; i++) arr[i] = bytes.charCodeAt(i)
    const url = URL.createObjectURL(new Blob([arr], { type: 'audio/wav' }))
    const audio = new Audio(url)
    audio.onended = () => URL.revokeObjectURL(url)
    audio.play().catch(() => {})
  } catch { /* 忽略播放失败 */ }
}

async function speakQuestion(text: string) {
  if (!voiceMode.value || !text) return
  try {
    const res = await voiceSpeak(text)
    if (res.audio_base64) playAudio(res.audio_base64)
  } catch { /* 语音失败不影响文字流程 */ }
}

async function toggleRecord() {
  if (recording.value) {
    mediaRecorder?.stop()
    recording.value = false
    return
  }
  if (!audioSupported) { ElMessage.warning('当前浏览器不支持录音'); return }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    audioChunks = []
    mediaRecorder = new MediaRecorder(stream)
    mediaRecorder.ondataavailable = (e) => { if (e.data.size) audioChunks.push(e.data) }
    mediaRecorder.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop())
      if (!audioChunks.length || !active.value) return
      const rawBlob = new Blob(audioChunks)
      const base64 = await blobToWavBase64(rawBlob).catch(() => '')
      submitting.value = true
      try {
        const res = await voiceAnswerMock(active.value.interview_id, {
          question: currentQuestion.value,
          audio_base64: base64,
          audio_format: 'wav',
        })
        if (res.degraded || !res.transcript) {
          ElMessage.warning('语音识别失败，请重试或切换到文字作答')
        } else {
          lastTranscript.value = res.transcript
          if (res.answer_audio_base64) playAudio(res.answer_audio_base64)
          await applyVoiceResult(res)
        }
      } finally { submitting.value = false }
    }
    mediaRecorder.start()
    recording.value = true
  } catch {
    ElMessage.warning('无法访问麦克风，请检查权限')
  }
}

async function applyVoiceResult(res: {
  followup: string; is_last: boolean; report: InterviewReport | null
  evaluation?: { model_answer?: string } | null
}) {
  currentFollowup.value = res.followup
  lastModelAnswer.value = res.evaluation?.model_answer || ''
  if (res.is_last && res.report) {
    report.value = res.report
    showReport.value = true
    await loadAll()
    ElMessage.success('面试完成，已生成综合报告')
  } else {
    const done = turns.value.length + 1
    currentQuestion.value = `第 ${done + 1} 题`
    try {
      const { listInterviewQuestions } = await import('@/api/interviews')
      const all = await listInterviewQuestions()
      const q = all.find((x) => x.question_id === active.value?.question_ids[done])
      if (q) {
        currentQuestion.value = q.question
        await speakQuestion(q.question)
      }
    } catch { /* 忽略 */ }
  }
  await nextTick()
  chatBox.value?.scrollTo({ top: chatBox.value.scrollHeight })
}

const typeLabels: Record<string, string> = {
  technical: '技术面', behavioral: '行为面', project: '项目深挖',
  scenario: '情景面', hr: 'HR 面', english: '英文面', mixed: '综合面试',
}
const difficultyLabels: Record<string, string> = {
  easy: '简单', medium: '中等', hard: '困难', mixed: '混合难度',
}
const statusLabels: Record<string, string> = { in_progress: '进行中', completed: '已完成' }
const lastModelAnswer = ref('')

async function loadAll() {
  loading.value = true
  try {
    const [i, j] = await Promise.all([listMockInterviews(), listJobs()])
    interviews.value = i
    jobs.value = j
    try { stats.value = await getInterviewStats() } catch { stats.value = null }
  } finally { loading.value = false }
}
onMounted(loadAll)

async function handleCreate() {
  if (!createForm.value.target_role && !createForm.value.job_id) {
    ElMessage.warning('请选择岗位或输入目标岗位'); return
  }
  const created = await createMockInterview({
    job_id: createForm.value.job_id || undefined,
    target_role: createForm.value.target_role || undefined,
    interview_type: createForm.value.interview_type,
    difficulty: createForm.value.difficulty,
    count: createForm.value.count,
  })
  ElMessage.success('模拟面试已创建')
  await loadAll()
  await openInterview(created.interview_id)
}

async function openInterview(id: string) {
  const [interview, history] = await Promise.all([
    getMockInterview(id), getMockInterviewTurns(id),
  ])
  active.value = interview
  turns.value = history
  report.value = interview.report && Object.keys(interview.report).length ? interview.report : null
  showReport.value = interview.status === 'completed'

  if (interview.status === 'in_progress') {
    // 当前题目：优先从题库取；这里用轮次推断下一题由后端按 question_ids 管理
    const done = history.length
    currentQuestion.value = `第 ${done + 1} 题（共 ${interview.question_ids.length} 题）`
    // 拉取题目文本
    try {
      const { listInterviewQuestions } = await import('@/api/interviews')
      const all = await listInterviewQuestions()
      const q = all.find(x => x.question_id === interview.question_ids[done])
      if (q) currentQuestion.value = q.question
    } catch { /* 忽略 */ }
  }
  await nextTick()
  chatBox.value?.scrollTo({ top: chatBox.value.scrollHeight })
}

async function handleAnswer() {
  if (!active.value || !answerText.value.trim()) { ElMessage.warning('请输入你的回答'); return }
  submitting.value = true
  try {
    const res = await answerMockInterview(active.value.interview_id, {
      question: currentQuestion.value,
      answer: answerText.value,
    })
    turns.value = [...turns.value, res.turn]
    currentFollowup.value = res.followup
    lastModelAnswer.value = res.evaluation?.model_answer || ''
    answerText.value = ''
    if (res.is_last && res.report) {
      report.value = res.report
      showReport.value = true
      await loadAll()
      ElMessage.success('面试完成，已生成综合报告')
    } else {
      const done = turns.value.length
      currentQuestion.value = `第 ${done + 1} 题（追问：${res.followup.slice(0, 30)}...）`
      try {
        const { listInterviewQuestions } = await import('@/api/interviews')
        const all = await listInterviewQuestions()
        const q = all.find(x => x.question_id === active.value?.question_ids[done])
        if (q) currentQuestion.value = q.question
      } catch { /* 忽略 */ }
    }
    await nextTick()
    chatBox.value?.scrollTo({ top: chatBox.value.scrollHeight })
  } finally { submitting.value = false }
}

async function handleDelete(id: string) {
  await ElMessageBox.confirm('确认删除这次模拟面试记录？', '提示', { type: 'warning' })
  await deleteMockInterview(id)
  if (active.value?.interview_id === id) { active.value = null; turns.value = [] }
  ElMessage.success('已删除')
  await loadAll()
}

function avgScore(scores: Record<string, number>) {
  const vals = Object.values(scores || {})
  return vals.length ? (vals.reduce((a, b) => a + b, 0) / vals.length).toFixed(1) : '-'
}
</script>

<template>
  <div class="page-header">
    <h2>模拟面试</h2>
    <p>AI 面试官逐轮提问与追问，实时评分，生成综合报告</p>
  </div>

  <el-row :gutter="16">
    <!-- 左侧：会话列表 + 创建 -->
    <el-col :span="7">
      <div class="card-section">
        <h3>开始新面试</h3>
        <el-form label-width="80px" size="small">
          <el-form-item label="岗位">
            <el-select v-model="createForm.job_id" placeholder="选择岗位（可选）" clearable style="width:100%">
              <el-option v-for="j in jobs" :key="j.job_id" :label="`${j.company} · ${j.title}`" :value="j.job_id" />
            </el-select>
          </el-form-item>
          <el-form-item label="或输入">
            <el-input v-model="createForm.target_role" placeholder="如：AI 工程师" />
          </el-form-item>
          <el-form-item label="类型">
            <el-select v-model="createForm.interview_type" style="width:100%">
              <el-option v-for="(label, key) in typeLabels" :key="key" :label="label" :value="key" />
            </el-select>
          </el-form-item>
          <el-form-item label="难度">
            <el-select v-model="createForm.difficulty" style="width:100%">
              <el-option v-for="(label, key) in difficultyLabels" :key="key" :label="label" :value="key" />
            </el-select>
          </el-form-item>
          <el-form-item label="题数">
            <el-input-number v-model="createForm.count" :min="1" :max="10" style="width:100%" />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" style="width:100%" :loading="loading" @click="handleCreate">开始面试</el-button>
          </el-form-item>
        </el-form>
      </div>

      <div class="card-section" v-if="stats && stats.sessions > 0">
        <h3>成长趋势</h3>
        <div class="stats-row">
          <span>已完成 <strong>{{ stats.sessions }}</strong> 次</span>
          <span>最新得分 <strong>{{ stats.latest_total_score ?? '-' }}</strong>/10</span>
          <span v-if="stats.score_change !== null" :class="stats.score_change >= 0 ? 'trend-up' : 'trend-down'">
            较首次 {{ stats.score_change >= 0 ? '+' : '' }}{{ stats.score_change }}
          </span>
        </div>
        <div class="stats-row stats-dims" v-if="Object.keys(stats.dimension_averages).length">
          <span v-for="(v, k) in stats.dimension_averages" :key="k" :class="{ 'weak-dim': k === stats?.weakest_dimension }">
            {{ dimLabels[k] || k }} {{ v }}
          </span>
        </div>
        <div v-if="stats.weakest_hint" class="weak-hint">💡 {{ stats.weakest_hint }}</div>
      </div>

      <div class="card-section">
        <h3>历史面试（{{ interviews.length }}）</h3>
        <div v-if="!interviews.length" class="empty-hint">暂无记录，开始一次模拟面试吧</div>
        <div v-for="item in interviews" :key="item.interview_id" class="interview-item"
             :class="{ active: active?.interview_id === item.interview_id }"
             @click="openInterview(item.interview_id)">
          <div class="interview-title">
            <span>{{ item.target_role || '未命名面试' }}</span>
            <el-tag :type="item.status === 'completed' ? 'success' : 'warning'" size="small">
              {{ statusLabels[item.status] || item.status }}
            </el-tag>
          </div>
          <div class="interview-meta">
            {{ typeLabels[item.interview_type] || item.interview_type }} · {{ item.created_at.slice(0, 16) }}
            <span v-if="item.total_score !== null">· 得分 {{ item.total_score }}</span>
          </div>
          <el-button type="danger" link size="small" @click.stop="handleDelete(item.interview_id)">删除</el-button>
        </div>
      </div>
    </el-col>

    <!-- 右侧：面试对话 -->
    <el-col :span="17">
      <div class="card-section interview-panel" v-if="active">
        <div class="panel-header">
          <h3>{{ active.target_role || '模拟面试' }} · {{ typeLabels[active.interview_type] || active.interview_type }}</h3>
          <el-tag :type="active.status === 'completed' ? 'success' : 'primary'">
            {{ statusLabels[active.status] || active.status }}
          </el-tag>
        </div>

        <div class="chat-box" ref="chatBox">
          <div v-for="(turn, idx) in turns" :key="turn.turn_id" class="chat-turn">
            <div class="chat-q"><strong>面试官（第 {{ idx + 1 }} 题）：</strong>{{ turn.question }}</div>
            <div class="chat-a"><strong>我：</strong>{{ turn.answer }}</div>
            <div class="chat-feedback">
              <el-tag size="small" type="success">综合 {{ avgScore(turn.scores) }}/10</el-tag>
              <span>{{ turn.feedback }}</span>
            </div>
            <div v-if="turn.followups?.length" class="chat-followup">
              <strong>追问：</strong>{{ turn.followups.join(' ') }}
            </div>
            <div v-if="idx === turns.length - 1 && lastModelAnswer" class="chat-model-answer">
              <strong>💡 参考答案：</strong>{{ lastModelAnswer }}
            </div>
          </div>

          <div v-if="active.status === 'in_progress'" class="current-question">
            <strong>面试官：</strong>{{ currentQuestion }}
          </div>
          <div v-if="currentFollowup && active.status === 'in_progress'" class="chat-followup">
            <strong>追问：</strong>{{ currentFollowup }}
          </div>
        </div>

        <div v-if="active.status === 'in_progress'" class="answer-area">
          <div class="mode-switch">
            <el-radio-group v-model="voiceMode" size="small">
              <el-radio-button :value="false">文字作答</el-radio-button>
              <el-radio-button :value="true" :disabled="!audioSupported">语音作答</el-radio-button>
            </el-radio-group>
            <el-button v-if="voiceMode && currentQuestion" size="small" text type="primary" @click="speakQuestion(currentQuestion)">
              播放题目语音
            </el-button>
          </div>

          <template v-if="voiceMode">
            <div class="voice-record-box">
              <el-button
                :type="recording ? 'danger' : 'primary'"
                :loading="submitting"
                :icon="recording ? 'Microphone' : 'Microphone'"
                @click="toggleRecord"
              >
                {{ recording ? '停止录音并提交' : '点击开始语音作答' }}
              </el-button>
              <span class="voice-hint">{{ recording ? '正在录音...' : '基于 qwen3.5-omni-plus，说完自动转写并评分' }}</span>
            </div>
            <div v-if="lastTranscript" class="transcript-box">
              <strong>识别到的回答：</strong>{{ lastTranscript }}
            </div>
          </template>
          <template v-else>
            <el-input v-model="answerText" type="textarea" :rows="4" placeholder="请输入你的回答（建议用 STAR 法则）" />
            <el-button type="primary" :loading="submitting" @click="handleAnswer" style="margin-top:10px">
              提交回答
            </el-button>
          </template>
        </div>

        <!-- 综合报告 -->
        <div v-if="showReport && report" class="report-box">
          <h3>综合面试报告</h3>
          <div class="report-score">
            <span class="score-label">综合得分</span>
            <span class="score-value">{{ report.total_score }}/10</span>
            <el-tag v-if="report.hire_recommendation" size="small">{{ report.hire_recommendation }}</el-tag>
          </div>
          <div class="dimensions">
            <div v-for="(score, dim) in report.dimension_scores" :key="dim" class="dim-item">
              <span>{{ dim }}</span>
              <el-progress :percentage="Math.round(score * 10)" :stroke-width="8" style="width:100px" />
              <span>{{ score }}</span>
            </div>
          </div>
          <p class="report-summary">{{ report.summary }}</p>
          <el-row :gutter="12">
            <el-col :span="8">
              <h4>优势</h4>
              <p v-for="(s, i) in report.strengths" :key="i">• {{ s }}</p>
            </el-col>
            <el-col :span="8">
              <h4>短板</h4>
              <p v-for="(s, i) in report.weaknesses" :key="i">• {{ s }}</p>
            </el-col>
            <el-col :span="8">
              <h4>建议</h4>
              <p v-for="(s, i) in report.suggestions" :key="i">• {{ s }}</p>
            </el-col>
          </el-row>
        </div>
      </div>
      <div class="card-section empty-panel" v-else>
        <el-empty description="选择或开始一次模拟面试" />
      </div>
    </el-col>
  </el-row>
</template>

<style scoped>
.card-section { margin-bottom: 16px; }
.interview-item { padding: 10px; border-radius: 6px; cursor: pointer; border: 1px solid var(--el-border-color-lighter); margin-bottom: 8px; position: relative; }
.interview-item:hover { background: var(--el-fill-color-light); }
.interview-item.active { border-color: var(--el-color-primary); background: var(--el-color-primary-light-9); }
.interview-title { display: flex; justify-content: space-between; align-items: center; font-weight: 500; }
.interview-meta { font-size: 12px; color: var(--el-text-color-secondary); margin: 4px 0; }
.empty-hint { color: var(--el-text-color-secondary); font-size: 13px; padding: 12px 0; }
.stats-row { display: flex; gap: 14px; flex-wrap: wrap; font-size: 13px; color: var(--el-text-color-regular); margin-bottom: 6px; }
.stats-dims { gap: 10px; }
.trend-up { color: var(--el-color-success); font-weight: 600; }
.trend-down { color: var(--el-color-danger); font-weight: 600; }
.weak-dim { color: var(--el-color-danger); font-weight: 600; }
.weak-hint { font-size: 12px; color: var(--el-text-color-secondary); background: var(--el-fill-color-light); padding: 6px 10px; border-radius: 6px; }
.interview-panel { min-height: 500px; }
.panel-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.panel-header h3 { margin: 0; }
.chat-box { background: var(--el-fill-color-blank); border: 1px solid var(--el-border-color-lighter); border-radius: 6px; padding: 14px; max-height: 420px; overflow-y: auto; }
.chat-turn { margin-bottom: 16px; padding-bottom: 12px; border-bottom: 1px dashed var(--el-border-color-lighter); }
.chat-q { margin-bottom: 8px; }
.chat-a { background: var(--el-fill-color-light); padding: 8px 10px; border-radius: 6px; margin-bottom: 8px; }
.chat-feedback { font-size: 13px; color: var(--el-text-color-regular); display: flex; gap: 8px; align-items: flex-start; }
.chat-followup { margin-top: 6px; font-size: 13px; color: var(--el-color-warning); }
.chat-model-answer { margin-top: 8px; font-size: 13px; color: var(--el-text-color-regular); background: var(--el-color-success-light-9); padding: 8px 10px; border-radius: 6px; line-height: 1.6; }
.current-question { background: var(--el-color-primary-light-9); padding: 10px 12px; border-radius: 6px; }
.answer-area { margin-top: 12px; }
.mode-switch { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.voice-record-box { display: flex; align-items: center; gap: 12px; padding: 12px; background: var(--el-fill-color-light); border-radius: 8px; }
.voice-hint { font-size: 12px; color: var(--el-text-color-secondary); }
.transcript-box { margin-top: 10px; padding: 10px 12px; background: var(--el-color-primary-light-9); border-radius: 6px; font-size: 13px; line-height: 1.6; }
.report-box { margin-top: 20px; padding: 16px; background: var(--el-fill-color-light); border-radius: 8px; }
.report-box h3 { margin: 0 0 12px; }
.report-score { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }
.score-label { color: var(--el-text-color-secondary); }
.score-value { font-size: 24px; font-weight: bold; color: var(--el-color-primary); }
.dimensions { display: flex; flex-wrap: wrap; gap: 16px; margin-bottom: 12px; }
.dim-item { display: flex; align-items: center; gap: 6px; }
.report-summary { line-height: 1.7; }
.report-box h4 { margin: 8px 0; font-size: 14px; }
.report-box p { font-size: 13px; margin: 4px 0; }
.empty-panel { min-height: 500px; display: flex; align-items: center; justify-content: center; }
</style>
