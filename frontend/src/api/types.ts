// ---- CandidateProfile ----
export interface CandidateProfile {
  name: string
  phone: string
  email: string
  city: string
  target_role: string
  preferred_locations: string
  homepage: string
  summary: string
  updated_at: string
}

// ---- ProfileEvidence ----
export interface ProfileEvidence {
  evidence_id: string
  category: string
  content: string
  title: string
  source_file: string
  source_page: number | null
  verified: boolean
  created_at: string
}

// ---- JobPosting ----
export interface JobPosting {
  job_id: string
  company: string
  title: string
  location: string
  raw_description: string
  source_url: string
  required_skills: string[]
  preferred_skills: string[]
  internship_requirements: string[]
  created_at: string
}

// ---- MatchAnalysis ----
export interface MatchAnalysis {
  analysis_id: string
  job_id: string
  score: number
  matched_requirements: string[]
  missing_requirements: string[]
  matched_preferred_skills: string[]
  missing_preferred_skills: string[]
  evidence_ids: string[]
  evidence_map: Record<string, string[]>
  resume_suggestions: string[]
  created_at: string
  analysis_type: string
  keyword_score: number | null
  semantic_score: number | null
  semantic_evidence_ids: string[]
  model_explanation: string
  is_stale: boolean
  invalidated_at: string
  suggestion_cards: Array<{
    skill: string
    suggestion: string
    evidence_ids: string[]
    evidence_preview: string[]
    confidence: number
    risk_level: string
  }>
  risk_flags: string[]
}

export interface MatchFeedback {
  feedback_id: string
  analysis_id: string
  rating: string
  issue_type: string
  comment: string
  correction: string
  created_at: string
}

// ---- ResumeVersion ----
export interface ResumeVersion {
  version_id: string
  job_id: string
  name: string
  content: string
  target_category: string
  fit_assessment: string
  evidence_basis: string
  gap_notes: string
  created_at: string
}

// ---- ApplicationRecord ----
export interface ApplicationRecord {
  application_id: string
  job_id: string
  status: string
  analysis_id: string
  resume_version: string
  resume_version_id: string
  submitted_at: string
  notes: string
  created_at: string
  updated_at: string
}

// ---- Library / RAG ----
export interface AskResponse {
  question: string
  answer: string
  sources: SearchResult[]
}

export interface SearchResult {
  source: string
  page?: number | null
  chunk_index: number
  chunk_id?: string
  heading_path?: string
  section_title?: string
  document_type?: string
  parser_strategy?: string
  chunk_strategy?: string
  token_count?: number
  quality_score?: number
  needs_ocr?: boolean
  content: string
  score: number
  accepted: boolean
}

export interface DocumentInspection {
  filename: string
  suffix: string
  file_type: string
  document_type: string
  parser_strategy: string
  page_count: number
  text_chars: number
  avg_chars_per_page: number
  image_count: number
  image_pages: number
  image_page_ratio: number
  rotated_pages: number[]
  has_text_layer: boolean
  needs_ocr: boolean
  requires_visual_review: boolean
  quality_score: number
  warnings: string[]
}

export interface DocumentInfo {
  name: string
  path: string
  size: number
}

export interface HistoryRecord {
  history_id: string
  question: string
  answer: string
  sources: any[]
  created_at: string
}

// ---- Agent ----
export interface AgentStepResponse {
  tool_name: string
  tool_input: Record<string, any>
  tool_output: string
  call_id: string
  latency_ms: number
  error_message: string
}

export interface AgentResponse {
  answer: string
  steps: AgentStepResponse[]
  success: boolean
  error: string
  run_id: string
}

export interface AgentMemory {
  memory_id: string
  memory_type: string
  content: string
  source: string
  confidence: number
  created_at: string
  updated_at: string
}

export interface AgentRun {
  run_id: string
  user_message: string
  final_answer: string
  success: boolean
  error: string
  tool_call_count: number
  latency_ms: number
  model: string
  context: Record<string, any>
  memory_snapshot: Record<string, any>[]
  created_at: string
}

export interface AgentToolCallRecord {
  call_id: string
  run_id: string
  tool_name: string
  tool_input: Record<string, any>
  tool_output: string
  latency_ms: number
  error_message: string
  created_at: string
}

// ---- Extraction Results ----
export interface ResumeExtraction {
  name: string
  phone: string
  email: string
  city: string
  target_role: string
  preferred_locations: string
  homepage: string
  summary: string
  education: string
  skill: string
  project: string
  award: string
  availability: string
}

export interface JobExtraction {
  company: string
  title: string
  location: string
  required_skills: string[]
  preferred_skills: string[]
  internship_requirements: string[]
}

export interface TailorResult {
  fit_assessment: string
  recommended_text: string
  evidence_basis: string
  gap_notes: string
}

// ---- Semantic Match ----
export interface SemanticMatchResult {
  semantic_score: number
  semantic_evidence_ids: string[]
  model_explanation: string
}

// ---- Interview ----
export interface InterviewQuestion {
  question_id: string
  job_id: string
  category: string
  difficulty: string
  question: string
  reference_points: string[]
  tags: string[]
  source: string
  created_at: string
}

export interface InterviewAnswer {
  answer_id: string
  question_id: string
  answer: string
  self_rating: number
  self_rating_tags: string[]
  ai_score: number | null
  ai_feedback: string
  review_notes: string
  created_at: string
}

export interface MockInterview {
  interview_id: string
  job_id: string
  target_role: string
  interview_type: string
  status: string
  question_ids: string[]
  current_index: number
  dimension_scores: Record<string, number>
  total_score: number | null
  report: InterviewReport
  summary: string
  created_at: string
  updated_at: string
}

export interface InterviewTurn {
  turn_id: string
  interview_id: string
  step_index: number
  question: string
  answer: string
  followups: string[]
  scores: Record<string, number>
  feedback: string
  highlights: string[]
  improvements: string[]
  created_at: string
}

export interface InterviewReport {
  total_score?: number
  dimension_scores?: Record<string, number>
  summary?: string
  strengths?: string[]
  weaknesses?: string[]
  suggestions?: string[]
  hire_recommendation?: string
}

export interface EvaluationResult {
  scores: Record<string, number>
  feedback: string
  highlights: string[]
  improvements: string[]
  model_answer?: string
}

export interface AtsReport {
  job_id: string
  company: string
  title: string
  total_keywords: number
  matched_keywords: string[]
  missing_keywords: string[]
  coverage_score: number
  details: Array<{ keyword: string; matched: boolean; required: boolean }>
  suggestions: string[]
}

export interface FollowUpItem {
  event_id: string
  application_id: string
  company: string
  job_title: string
  action: string
  due_date: string
  overdue: boolean
  today: boolean
}

export interface InterviewStats {
  sessions: number
  latest_total_score: number | null
  score_change: number | null
  trend: Array<{
    interview_id: string
    target_role: string
    interview_type: string
    date: string
    total_score: number | null
    dimension_scores: Record<string, number>
  }>
  dimension_averages: Record<string, number>
  weakest_dimension: string
  weakest_hint: string
  type_averages: Record<string, number>
}

export interface ApplicationEvent {
  event_id: string
  application_id: string
  event_type: string
  payload: Record<string, unknown>
  note: string
  created_at: string
}
