<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  listInterviewQuestions,
  addInterviewQuestion,
  generateInterviewQuestions,
  deleteInterviewQuestion,
  listInterviewAnswers,
  addInterviewAnswer,
  updateInterviewAnswer,
  deleteInterviewAnswer,
  evaluateAnswer,
} from '@/api/interviews'
import { listJobs } from '@/api/jobs'
import type { InterviewQuestion, InterviewAnswer, EvaluationResult, JobPosting } from '@/api/types'

const questions = ref<InterviewQuestion[]>([])
const answers = ref<InterviewAnswer[]>([])
const jobs = ref<JobPosting[]>([])
const loading = ref(false)
const activeTab = ref('bank')

const categoryLabels: Record<string, string> = {
  technical: '技术面', behavioral: '行为面', project: '项目深挖', hr: 'HR 面', scenario: '情景题',
}
const difficultyLabels: Record<string, string> = { easy: '简单', medium: '中等', hard: '困难' }
const difficultyColors: Record<string, string> = { easy: 'success', medium: 'warning', hard: 'danger' }

const newQuestion = ref({ job_id: '', category: 'technical', difficulty: 'medium', question: '', tags: '' })
const genForm = ref({ role: '', interview_type: 'mixed', count: 5, job_id: '' })

// 作答弹窗
const answerDialog = ref(false)
const currentQuestion = ref<InterviewQuestion | null>(null)
const answerForm = ref({ answer: '', self_rating: 3 })
const evaluation = ref<EvaluationResult | null>(null)
const evaluating = ref(false)

const reviewDialog = ref(false)
const currentAnswer = ref<InterviewAnswer | null>(null)
const reviewForm = ref({ review_notes: '' })

const filteredQuestions = computed(() => questions.value)

async function loadAll() {
  loading.value = true
  try {
    const [q, a, j] = await Promise.all([
      listInterviewQuestions(), listInterviewAnswers(), listJobs(),
    ])
    questions.value = q
    answers.value = a
    jobs.value = j
  } finally { loading.value = false }
}
onMounted(loadAll)

function categoryLabel(c: string) { return categoryLabels[c] || c }

async function handleAddQuestion() {
  if (!newQuestion.value.question.trim()) { ElMessage.warning('请输入题目'); return }
  await addInterviewQuestion({
    job_id: newQuestion.value.job_id,
    category: newQuestion.value.category,
    difficulty: newQuestion.value.difficulty,
    question: newQuestion.value.question,
    tags: newQuestion.value.tags.split(/[,，]/).map(s => s.trim()).filter(Boolean),
  })
  ElMessage.success('题目已加入题库')
  newQuestion.value.question = ''
  newQuestion.value.tags = ''
  await loadAll()
}

async function handleGenerate() {
  loading.value = true
  try {
    const created = await generateInterviewQuestions({
      role: genForm.value.role || undefined,
      interview_type: genForm.value.interview_type,
      count: genForm.value.count,
      job_id: genForm.value.job_id || undefined,
    })
    ElMessage.success(`AI 生成了 ${created.length} 道题目`)
    await loadAll()
  } finally { loading.value = false }
}

async function handleDeleteQuestion(id: string) {
  await ElMessageBox.confirm('确认删除这道题？相关作答记录也会删除。', '提示', { type: 'warning' })
  await deleteInterviewQuestion(id)
  ElMessage.success('已删除')
  await loadAll()
}

function openAnswer(q: InterviewQuestion) {
  currentQuestion.value = q
  answerForm.value = { answer: '', self_rating: 3 }
  evaluation.value = null
  answerDialog.value = true
}

async function handleEvaluate() {
  if (!currentQuestion.value || !answerForm.value.answer.trim()) {
    ElMessage.warning('请先作答'); return
  }
  evaluating.value = true
  try {
    evaluation.value = await evaluateAnswer({
      role: currentQuestion.value.job_id || '',
      question: currentQuestion.value.question,
      answer: answerForm.value.answer,
    })
  } finally { evaluating.value = false }
}

async function handleSaveAnswer() {
  if (!currentQuestion.value) return
  if (!answerForm.value.answer.trim()) { ElMessage.warning('请先作答'); return }
  await addInterviewAnswer({
    question_id: currentQuestion.value.question_id,
    answer: answerForm.value.answer,
    self_rating: answerForm.value.self_rating,
  })
  ElMessage.success('作答已保存')
  answerDialog.value = false
  await loadAll()
}

function getQuestionText(qid: string) {
  return questions.value.find(q => q.question_id === qid)?.question || qid
}

function openReview(a: InterviewAnswer) {
  currentAnswer.value = a
  reviewForm.value = { review_notes: a.review_notes }
  reviewDialog.value = true
}

async function handleSaveReview() {
  if (!currentAnswer.value) return
  await updateInterviewAnswer(currentAnswer.value.answer_id, {
    review_notes: reviewForm.value.review_notes,
  })
  ElMessage.success('复盘已保存')
  reviewDialog.value = false
  await loadAll()
}

async function handleDeleteAnswer(id: string) {
  await ElMessageBox.confirm('确认删除这条作答记录？', '提示', { type: 'warning' })
  await deleteInterviewAnswer(id)
  ElMessage.success('已删除')
  await loadAll()
}
</script>

<template>
  <div class="page-header">
    <h2>面试题库</h2>
    <p>沉淀面试题目与作答复盘，形成个人面试知识库</p>
  </div>

  <el-tabs v-model="activeTab">
    <!-- 题库 -->
    <el-tab-pane label="面试题库" name="bank">
      <div class="card-section">
        <h3>AI 批量生成题目</h3>
        <el-form :inline="true" label-width="70px">
          <el-form-item label="目标岗位">
            <el-select v-model="genForm.job_id" placeholder="选择岗位（可选）" clearable style="width:180px">
              <el-option v-for="j in jobs" :key="j.job_id" :label="`${j.company} · ${j.title}`" :value="j.job_id" />
            </el-select>
          </el-form-item>
          <el-form-item label="或输入岗位">
            <el-input v-model="genForm.role" placeholder="如：AI 工程师" style="width:150px" />
          </el-form-item>
          <el-form-item label="类型">
            <el-select v-model="genForm.interview_type" style="width:120px">
              <el-option label="综合" value="mixed" />
              <el-option label="技术面" value="technical" />
              <el-option label="行为面" value="behavioral" />
              <el-option label="项目深挖" value="project" />
            </el-select>
          </el-form-item>
          <el-form-item label="数量">
            <el-input-number v-model="genForm.count" :min="1" :max="10" />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :loading="loading" @click="handleGenerate">生成题目</el-button>
          </el-form-item>
        </el-form>
      </div>

      <div class="card-section">
        <h3>手动添加题目</h3>
        <el-form :inline="true" label-width="70px">
          <el-form-item label="题目">
            <el-input v-model="newQuestion.question" placeholder="输入面试题目" style="width:300px" />
          </el-form-item>
          <el-form-item label="类型">
            <el-select v-model="newQuestion.category" style="width:110px">
              <el-option v-for="(label, key) in categoryLabels" :key="key" :label="label" :value="key" />
            </el-select>
          </el-form-item>
          <el-form-item label="难度">
            <el-select v-model="newQuestion.difficulty" style="width:100px">
              <el-option v-for="(label, key) in difficultyLabels" :key="key" :label="label" :value="key" />
            </el-select>
          </el-form-item>
          <el-form-item label="标签">
            <el-input v-model="newQuestion.tags" placeholder="逗号分隔" style="width:140px" />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" @click="handleAddQuestion">添加</el-button>
          </el-form-item>
        </el-form>
      </div>

      <div class="card-section">
        <h3>题目列表（{{ filteredQuestions.length }}）</h3>
        <el-table :data="filteredQuestions" v-loading="loading" stripe>
          <el-table-column prop="question" label="题目" min-width="280" show-overflow-tooltip />
          <el-table-column label="类型" width="100">
            <template #default="{ row }">{{ categoryLabel(row.category) }}</template>
          </el-table-column>
          <el-table-column label="难度" width="90">
            <template #default="{ row }">
              <el-tag :type="difficultyColors[row.difficulty] || 'info'" size="small">
                {{ difficultyLabels[row.difficulty] || row.difficulty }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="来源" width="90">
            <template #default="{ row }">
              <el-tag :type="row.source === 'ai' ? 'success' : 'info'" size="small">
                {{ row.source === 'ai' ? 'AI' : row.source === 'mock' ? '模拟面试' : '手动' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="180" fixed="right">
            <template #default="{ row }">
              <el-button type="primary" link size="small" @click="openAnswer(row)">作答</el-button>
              <el-button type="danger" link size="small" @click="handleDeleteQuestion(row.question_id)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </el-tab-pane>

    <!-- 作答记录 -->
    <el-tab-pane label="作答与复盘" name="answers">
      <div class="card-section">
        <h3>作答记录（{{ answers.length }}）</h3>
        <el-table :data="answers" stripe>
          <el-table-column label="题目" min-width="220" show-overflow-tooltip>
            <template #default="{ row }">{{ getQuestionText(row.question_id) }}</template>
          </el-table-column>
          <el-table-column prop="answer" label="我的回答" min-width="260" show-overflow-tooltip />
          <el-table-column label="自评" width="80">
            <template #default="{ row }">{{ row.self_rating }}/5</template>
          </el-table-column>
          <el-table-column label="AI 评分" width="90">
            <template #default="{ row }">
              <span v-if="row.ai_score !== null">{{ row.ai_score }}</span>
              <span v-else>-</span>
            </template>
          </el-table-column>
          <el-table-column prop="created_at" label="时间" width="160" />
          <el-table-column label="操作" width="160" fixed="right">
            <template #default="{ row }">
              <el-button type="primary" link size="small" @click="openReview(row)">复盘</el-button>
              <el-button type="danger" link size="small" @click="handleDeleteAnswer(row.answer_id)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </el-tab-pane>
  </el-tabs>

  <!-- 作答弹窗 -->
  <el-dialog v-model="answerDialog" :title="currentQuestion?.question" width="700px">
    <div v-if="currentQuestion?.reference_points?.length" class="hint-box">
      <strong>考察点：</strong>{{ currentQuestion.reference_points.join('、') }}
    </div>
    <el-input
      v-model="answerForm.answer"
      type="textarea"
      :rows="6"
      placeholder="请用 STAR 法则作答：背景-任务-行动-结果。建议包含具体数据。"
    />
    <div class="rating-row">
      <span>自评：</span>
      <el-rate v-model="answerForm.self_rating" :max="5" />
    </div>
    <div v-if="evaluation" class="eval-box">
      <h4>AI 评估</h4>
      <div class="score-row">
        <span v-for="(score, dim) in evaluation.scores" :key="dim" class="score-item">
          {{ dim }}: <strong>{{ score }}</strong>
        </span>
      </div>
      <p>{{ evaluation.feedback }}</p>
      <p v-if="evaluation.highlights.length"><strong>亮点：</strong>{{ evaluation.highlights.join('；') }}</p>
      <p v-if="evaluation.improvements.length"><strong>改进：</strong>{{ evaluation.improvements.join('；') }}</p>
    </div>
    <template #footer>
      <el-button :loading="evaluating" @click="handleEvaluate">AI 评估</el-button>
      <el-button type="primary" @click="handleSaveAnswer">保存作答</el-button>
    </template>
  </el-dialog>

  <!-- 复盘弹窗 -->
  <el-dialog v-model="reviewDialog" title="复盘笔记" width="600px">
    <p class="hint-box">{{ getQuestionText(currentAnswer?.question_id || '') }}</p>
    <p class="answer-preview">{{ currentAnswer?.answer }}</p>
    <el-input v-model="reviewForm.review_notes" type="textarea" :rows="4" placeholder="记录复盘要点、改进方向..." />
    <template #footer>
      <el-button type="primary" @click="handleSaveReview">保存</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.hint-box { background: var(--el-fill-color-light); padding: 10px 12px; border-radius: 6px; margin-bottom: 12px; font-size: 13px; }
.rating-row { display: flex; align-items: center; gap: 12px; margin: 14px 0; }
.eval-box { background: var(--el-fill-color-light); padding: 12px; border-radius: 6px; }
.eval-box h4 { margin: 0 0 8px; }
.eval-box p { margin: 6px 0; font-size: 13px; }
.score-row { display: flex; gap: 16px; flex-wrap: wrap; margin-bottom: 8px; }
.answer-preview { background: var(--el-fill-color-blank); padding: 10px; border-radius: 6px; color: var(--el-text-color-regular); }
</style>
