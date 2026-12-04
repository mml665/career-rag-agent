<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { listJobs } from '@/api/jobs'
import { liveAssist } from '@/api/interviews'
import type { JobPosting } from '@/api/types'

const jobs = ref<JobPosting[]>([])
const jobId = ref('')
const questionInput = ref('')
const loading = ref(false)
const recording = ref(false)
const submitting = ref(false)
const history = ref<
  Array<{
    question: string
    transcript: string
    outline: string[]
    key_terms: string[]
    opener: string
    warning: string
    sources: Array<{ source: string; section: string; score: number }>
  }>
>([])

let mediaRecorder: MediaRecorder | null = null
let audioChunks: Blob[] = []
let stream: MediaStream | null = null
const audioSupported = typeof navigator !== 'undefined' && !!navigator.mediaDevices?.getUserMedia

onMounted(async () => {
  try { jobs.value = await listJobs() } catch {}
})

// 与模拟面试页同款：blob → 16kHz 单声道 WAV → base64
async function blobToWavBase64(blob: Blob): Promise<string> {
  const ctx = new AudioContext()
  try {
    const arrayBuffer = await blob.arrayBuffer()
    const decoded = await ctx.decodeAudioData(arrayBuffer)
    const targetRate = 16000
    const frames = Math.ceil(decoded.duration * decoded.sampleRate)
    const channelData = decoded.getChannelData(0)
    const ratio = decoded.sampleRate / targetRate
    const outFrames = Math.ceil(frames / ratio)
    const pcm = new Int16Array(outFrames)
    for (let i = 0; i < outFrames; i++) {
      const srcIdx = Math.min(Math.floor(i * ratio), frames - 1)
      const v = Math.max(-1, Math.min(1, channelData[srcIdx]))
      pcm[i] = v < 0 ? v * 0x8000 : v * 0x7fff
    }
    const buf = new ArrayBuffer(44 + pcm.length * 2)
    const view = new DataView(buf)
    const writeStr = (offset: number, s: string) => { for (let i = 0; i < s.length; i++) view.setUint8(offset + i, s.charCodeAt(i)) }
    writeStr(0, 'RIFF'); view.setUint32(4, 36 + pcm.length * 2, true); writeStr(8, 'WAVE')
    writeStr(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true)
    view.setUint32(24, targetRate, true); view.setUint32(28, targetRate * 2, true)
    view.setUint16(32, 2, true); view.setUint16(34, 16, true)
    writeStr(36, 'data'); view.setUint32(40, pcm.length * 2, true)
    new Int16Array(buf, 44).set(pcm)
    const bytes = new Uint8Array(buf)
    let bin = ''
    const step = 0x8000
    for (let i = 0; i < bytes.length; i += step) {
      bin += String.fromCharCode(...bytes.subarray(i, i + step))
    }
    return btoa(bin)
  } finally { ctx.close() }
}

async function ask(question: string, audioBase64 = '') {
  loading.value = true
  submitting.value = audioBase64 !== ''
  try {
    const res = await liveAssist({
      question,
      audio_base64: audioBase64 || undefined,
      job_id: jobId.value || undefined,
    })
    history.value = [res, ...history.value]
    questionInput.value = ''
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '提词失败，请重试')
  } finally { loading.value = false; submitting.value = false }
}

async function handleAsk() {
  if (!questionInput.value.trim()) { ElMessage.warning('请输入面试官的问题'); return }
  await ask(questionInput.value.trim())
}

async function toggleRecord() {
  if (recording.value) {
    mediaRecorder?.stop()
    recording.value = false
    return
  }
  if (!audioSupported) { ElMessage.warning('当前浏览器不支持录音'); return }
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    audioChunks = []
    mediaRecorder = new MediaRecorder(stream)
    mediaRecorder.ondataavailable = (e) => { if (e.data.size) audioChunks.push(e.data) }
    mediaRecorder.onstop = async () => {
      stream?.getTracks().forEach((t) => t.stop())
      if (!audioChunks.length) return
      const rawBlob = new Blob(audioChunks)
      const base64 = await blobToWavBase64(rawBlob).catch(() => '')
      if (!base64) { ElMessage.warning('录音处理失败'); return }
      await ask('', base64)
    }
    mediaRecorder.start()
    recording.value = true
  } catch {
    ElMessage.warning('无法访问麦克风，请检查权限')
  }
}

async function copyOutline(item: { opener: string; outline: string[]; key_terms: string[] }) {
  const text = [item.opener, ...item.outline].join('\n')
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('要点已复制')
  } catch { ElMessage.warning('复制失败') }
}
</script>

<template>
  <div class="page-header">
    <h2>实时提词器</h2>
    <p>面试中输入（或说出）面试官的问题，几秒内给出可口述的回答要点（对标 CoPilot Interview Live Mode）</p>
  </div>

  <div class="card-section">
    <h3>提问</h3>
    <el-form label-width="90px" @submit.prevent="handleAsk">
      <el-form-item label="目标岗位">
        <el-select v-model="jobId" placeholder="选择岗位（可选，用于贴合 JD）" clearable style="width:100%">
          <el-option v-for="j in jobs" :key="j.job_id" :label="`${j.company} · ${j.title}`" :value="j.job_id" />
        </el-select>
      </el-form-item>
      <el-form-item label="问题">
        <el-input
          v-model="questionInput"
          type="textarea"
          :rows="3"
          placeholder="把面试官刚问的问题打进来，回车或点击提词"
          :disabled="loading"
          @keydown.enter.exact.prevent="handleAsk"
        />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" :loading="loading" @click="handleAsk">⚡ 提词</el-button>
        <el-button
          :type="recording ? 'danger' : 'default'"
          :loading="submitting"
          @click="toggleRecord"
        >
          {{ recording ? '⏹ 结束录音并提词' : '🎙 说出问题' }}
        </el-button>
        <span class="record-hint">{{ recording ? '正在录音，说完点击结束' : '不方便打字？直接说出面试官的问题' }}</span>
      </el-form-item>
    </el-form>
  </div>

  <div class="card-section" v-if="history.length">
    <h3>提词结果（最新在上）</h3>
    <div v-for="(item, idx) in history" :key="idx" class="assist-card">
      <div class="assist-question">
        <el-tag size="small" type="danger">Q</el-tag>
        <strong>{{ item.question }}</strong>
        <span v-if="item.transcript && item.transcript !== item.question" class="assist-transcript">（语音识别：{{ item.transcript }}）</span>
        <el-button size="small" text type="primary" @click="copyOutline(item)">复制要点</el-button>
      </div>
      <div v-if="item.opener" class="assist-opener">💬 开场白：{{ item.opener }}</div>
      <ol class="assist-outline">
        <li v-for="(line, i) in item.outline" :key="i">{{ line }}</li>
      </ol>
      <div v-if="item.key_terms?.length" class="assist-terms">
        <el-tag v-for="t in item.key_terms" :key="t" size="small" type="warning" style="margin:2px">{{ t }}</el-tag>
      </div>
      <div v-if="item.warning" class="assist-warning">⚠ {{ item.warning }}</div>
      <div v-if="item.sources?.length" class="assist-sources">
        依据资料：
        <el-tag v-for="s in item.sources" :key="s.source + s.section" size="small" style="margin:2px">
          {{ s.source }}{{ s.section && s.section !== '全文' ? ' · ' + s.section : '' }}
        </el-tag>
      </div>
    </div>
  </div>
  <div class="card-section" v-else>
    <el-empty description="还没有提词记录。面试中把问题贴进来，我会基于你的履历证据和资料库给出回答要点。" :image-size="80" />
  </div>
</template>

<style scoped>
.record-hint { margin-left: 12px; font-size: 12px; color: var(--el-text-color-secondary); }
.assist-card {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  padding: 12px 14px;
  margin-bottom: 12px;
  background: var(--el-fill-color-blank);
}
.assist-question { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.assist-transcript { font-size: 12px; color: var(--el-text-color-secondary); }
.assist-opener {
  margin-top: 8px;
  padding: 8px 10px;
  background: var(--el-color-primary-light-9);
  border-radius: 6px;
  font-size: 13px;
}
.assist-outline { margin: 10px 0 6px; padding-left: 22px; font-size: 14px; line-height: 1.8; }
.assist-warning { margin-top: 6px; font-size: 12px; color: var(--el-color-warning); }
.assist-sources { margin-top: 8px; font-size: 12px; color: var(--el-text-color-secondary); }
</style>
