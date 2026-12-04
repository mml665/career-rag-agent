import api from './index'
import type {
  InterviewQuestion,
  InterviewAnswer,
  EvaluationResult,
  MockInterview,
  InterviewTurn,
  InterviewReport,
  ApplicationEvent,
  InterviewStats,
  FollowUpItem,
} from './types'

// ---- 面试题库 ----
export const listInterviewQuestions = (params?: { job_id?: string; category?: string }) =>
  api.get<InterviewQuestion[]>('/interview/questions', { params }).then((r) => r.data)

export const addInterviewQuestion = (data: Partial<InterviewQuestion>) =>
  api.post<InterviewQuestion>('/interview/questions', data).then((r) => r.data)

export const generateInterviewQuestions = (data: {
  role?: string
  interview_type?: string
  count?: number
  job_id?: string
}) => api.post<InterviewQuestion[]>('/interview/questions/generate', data).then((r) => r.data)

export const deleteInterviewQuestion = (id: string) =>
  api.delete(`/interview/questions/${id}`)

// ---- 作答记录 ----
export const listInterviewAnswers = (questionId?: string) =>
  api.get<InterviewAnswer[]>('/interview/answers', {
    params: questionId ? { question_id: questionId } : {},
  }).then((r) => r.data)

export const addInterviewAnswer = (data: {
  question_id: string
  answer: string
  self_rating?: number
  self_rating_tags?: string[]
}) => api.post<InterviewAnswer>('/interview/answers', data).then((r) => r.data)

export const updateInterviewAnswer = (id: string, data: Partial<InterviewAnswer>) =>
  api.put<InterviewAnswer>(`/interview/answers/${id}`, data).then((r) => r.data)

export const deleteInterviewAnswer = (id: string) =>
  api.delete(`/interview/answers/${id}`)

export const evaluateAnswer = (data: { role?: string; question: string; answer: string }) =>
  api.post<EvaluationResult>('/interview/evaluate', data).then((r) => r.data)

// ---- 模拟面试 ----
export const listMockInterviews = () =>
  api.get<MockInterview[]>('/interview/mock').then((r) => r.data)

export const createMockInterview = (data: {
  job_id?: string
  target_role?: string
  interview_type?: string
  difficulty?: string
  question_ids?: string[]
  count?: number
}) => api.post<MockInterview>('/interview/mock', data).then((r) => r.data)

export const getMockInterview = (id: string) =>
  api.get<MockInterview>(`/interview/mock/${id}`).then((r) => r.data)

export const getMockInterviewTurns = (id: string) =>
  api.get<InterviewTurn[]>(`/interview/mock/${id}/turns`).then((r) => r.data)

export const answerMockInterview = (
  id: string,
  data: { question: string; answer: string },
) => api.post<{
  turn: InterviewTurn
  followup: string
  evaluation: EvaluationResult
  is_last: boolean
  report: InterviewReport | null
}>(`/interview/mock/${id}/answer`, data).then((r) => r.data)

export const deleteMockInterview = (id: string) =>
  api.delete(`/interview/mock/${id}`)

export const getInterviewStats = () =>
  api.get<InterviewStats>('/interview/stats').then((r) => r.data)

export const getFollowUps = (days = 7) =>
  api.get<FollowUpItem[]>('/applications/follow-ups', { params: { days } }).then((r) => r.data)

// ---- 语音面试 ----
export const voiceSpeak = (text: string) =>
  api.post<{ audio_base64: string; text: string; degraded: boolean }>(
    '/interview/voice/speak', { text },
  ).then((r) => r.data)

export const voiceAnswerMock = (
  id: string,
  data: { question: string; audio_base64: string; audio_format?: string },
) => api.post<{
  transcript: string
  followup: string
  answer_audio_base64: string
  evaluation: EvaluationResult | null
  is_last: boolean
  report: InterviewReport | null
  degraded: boolean
}>(`/interview/mock/${id}/voice-answer`, data).then((r) => r.data)

// ---- 投递事件 ----
export const listApplicationEvents = (applicationId: string) =>
  api.get<ApplicationEvent[]>(`/applications/${applicationId}/events`).then((r) => r.data)

export const addApplicationEvent = (
  applicationId: string,
  data: { event_type?: string; payload?: Record<string, unknown>; note?: string },
) => api.post<ApplicationEvent>(`/applications/${applicationId}/events`, data).then((r) => r.data)

export const deleteApplicationEvent = (id: string) =>
  api.delete(`/applications/events/${id}`)

// ---- 工作区：看板/日历/导入导出/看板统计 ----
export const getKanban = () => api.get<{
  columns: Record<string, Array<Record<string, unknown>>>
  overdue: Array<Record<string, unknown>>
  today: string
}>('/workspace/kanban').then((r) => r.data)

export const getCalendar = () => api.get<{
  events: Array<{ date: string; type: string; title: string; application_id: string; note?: string }>
}>('/workspace/calendar').then((r) => r.data)

export const getOffers = () => api.get<{
  offers: Array<Record<string, unknown>>
}>('/workspace/offers').then((r) => r.data)

export const getDashboard = () => api.get<{
  summary: Record<string, unknown>
  funnel: Record<string, number>
  feedback_distribution: Record<string, number>
  trend: Array<{ date: string; count: number }>
  agent_runs: number
  agent_success_rate: number | null
}>('/workspace/dashboard').then((r) => r.data)

export const exportData = () => api.get('/workspace/export', { responseType: 'blob' })

export const exportApplicationsCsv = () =>
  api.get('/workspace/export/csv', { responseType: 'blob' })

export const importData = (file: File) => {
  const form = new FormData()
  form.append('file', file)
  return api.post<{ ok: boolean; imported: Record<string, number> }>(
    '/workspace/import', form, { headers: { 'Content-Type': 'multipart/form-data' } },
  ).then((r) => r.data)
}

export const liveAssist = (data: {
  question?: string
  audio_base64?: string
  audio_format?: string
  role?: string
  job_id?: string
}) => api.post<{
  question: string
  transcript: string
  outline: string[]
  key_terms: string[]
  opener: string
  warning: string
  sources: Array<{ source: string; section: string; score: number }>
}>('/interview/live-assist', data).then((r) => r.data)
