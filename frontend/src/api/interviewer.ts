import axios from 'axios'
import { ElMessage } from 'element-plus'
import api from './index'

/** 面试官空间专用实例：自动附带口令派生 token */
const ivApi = axios.create({ baseURL: '/api', timeout: 120000 })

const TOKEN_KEY = 'interviewer-token'

export const interviewerToken = () => localStorage.getItem(TOKEN_KEY) || ''
export const isInterviewerVerified = () => Boolean(interviewerToken())

ivApi.interceptors.request.use((config) => {
  config.headers['X-Interviewer-Token'] = interviewerToken()
  return config
})

ivApi.interceptors.response.use(
  (res) => res,
  (err) => {
    const msg = err.response?.data?.detail || err.message || '请求失败'
    ElMessage.error(msg)
    if (err.response?.status === 401) localStorage.removeItem(TOKEN_KEY)
    return Promise.reject(err)
  },
)

export const interviewerAuth = (passcode: string) =>
  api
    .post<{ token: string }>('/interviewer/auth', { passcode })
    .then((r) => {
      localStorage.setItem(TOKEN_KEY, r.data.token)
      return r.data.token
    })

export const interviewerLogout = () => localStorage.removeItem(TOKEN_KEY)

export interface InterviewerSession {
  interview_id: string
  candidate_name: string
  target_role: string
  interview_type: string
  status: string
  mode: string
  question_ids: string[]
  total_score: number | null
  summary: string
  report: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface InterviewerTurn {
  turn_id: string
  step_index: number
  question: string
  answer: string
  followups?: string[]
  scores: Record<string, number>
  feedback: string
  highlights?: string[]
  improvements?: string[]
  created_at?: string
}

export interface InterviewerOverview {
  official_sessions: InterviewerSession[]
  practice_sessions: InterviewerSession[]
  question_stats: {
    total: number
    by_category: Record<string, number>
    by_difficulty: Record<string, number>
  }
}

export const interviewerOverview = () =>
  ivApi.get<InterviewerOverview>('/interviewer/overview').then((r) => r.data)

export const interviewerInterviewDetail = (id: string) =>
  ivApi.get<InterviewerSession & { turns: InterviewerTurn[] }>(
    `/interviewer/interviews/${id}`
  ).then((r) => r.data)

export const interviewerListQuestions = () =>
  ivApi.get<unknown[]>('/interviewer/questions').then((r) => r.data)

export const interviewerAddQuestion = (data: {
  question: string
  category?: string
  difficulty?: string
  reference_points?: string[]
  tags?: string[]
}) => ivApi.post('/interviewer/questions', data).then((r) => r.data)

export const interviewerDeleteQuestion = (id: string) =>
  ivApi.delete(`/interviewer/questions/${id}`)

export const interviewerCreateSession = (data: {
  candidate_name?: string
  target_role?: string
  interview_type?: string
  count?: number
  question_ids?: string[]
}) =>
  ivApi
    .post<InterviewerSession>('/interviewer/sessions', data)
    .then((r) => r.data)

export const interviewerAddTurn = (
  id: string,
  data: {
    question: string
    answer?: string
    interviewer_score?: number
    note?: string
  }
) =>
  ivApi
    .post<{ turn_id: string; step_index: number }>(
      `/interviewer/sessions/${id}/turns`,
      data
    )
    .then((r) => r.data)

export const interviewerScoreTurn = (
  id: string,
  turnId: string,
  data: { score: number; note?: string }
) =>
  ivApi
    .post<{ turn_id: string; score: number; session_total: number }>(
      `/interviewer/sessions/${id}/turns/${turnId}/score`,
      data
    )
    .then((r) => r.data)

export const interviewerCompleteSession = (id: string) =>
  ivApi
    .post<InterviewerSession>(`/interviewer/sessions/${id}/complete`)
    .then((r) => r.data)

export const interviewerAiEvaluate = (data: {
  role?: string
  question: string
  answer: string
}) =>
  ivApi
    .post<{
      scores: Record<string, number>
      feedback: string
      highlights: string[]
      improvements: string[]
      model_answer?: string
    }>('/interviewer/ai-evaluate', data)
    .then((r) => r.data)
