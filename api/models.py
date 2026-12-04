from pydantic import BaseModel


# ---- CandidateProfile ----

class CandidateProfileResponse(BaseModel):
    name: str = ""
    phone: str = ""
    email: str = ""
    city: str = ""
    target_role: str = ""
    preferred_locations: str = ""
    homepage: str = ""
    summary: str = ""
    updated_at: str = ""


class CandidateProfileCreate(BaseModel):
    name: str = ""
    phone: str = ""
    email: str = ""
    city: str = ""
    target_role: str = ""
    preferred_locations: str = ""
    homepage: str = ""
    summary: str = ""


# ---- ProfileEvidence ----

class ProfileEvidenceResponse(BaseModel):
    evidence_id: str
    category: str
    content: str
    title: str = ""
    source_file: str = ""
    source_page: int | None = None
    verified: bool = True
    created_at: str = ""


class ProfileEvidenceCreate(BaseModel):
    category: str
    content: str
    title: str = ""
    source_file: str = ""
    source_page: int | None = None
    verified: bool = True


class ProfileEvidenceUpdate(BaseModel):
    category: str
    content: str
    source_file: str = ""
    source_page: int | None = None
    verified: bool = True


class ProfileSectionsRequest(BaseModel):
    sections: dict[str, str]
    source_file: str = ""
    verified: bool = True


# ---- JobPosting ----

class JobPostingResponse(BaseModel):
    job_id: str
    company: str
    title: str
    location: str
    raw_description: str
    source_url: str = ""
    required_skills: list[str] = []
    preferred_skills: list[str] = []
    internship_requirements: list[str] = []
    created_at: str = ""


class JobPostingCreate(BaseModel):
    company: str
    title: str
    location: str = ""
    raw_description: str
    source_url: str = ""
    required_skills: list[str] = []
    preferred_skills: list[str] = []
    internship_requirements: list[str] = []


class JobImportRequest(BaseModel):
    """岗位导入：粘贴 JD 文本或招聘页 URL（二选一或同时提供）。"""
    text: str = ""
    url: str = ""


class LiveAssistRequest(BaseModel):
    """实时提词：文本问题或面试官语音（二进制 base64）。"""
    question: str = ""
    audio_base64: str = ""
    audio_format: str = "wav"
    role: str = ""
    job_id: str = ""


# ---- MatchAnalysis ----

class MatchAnalysisResponse(BaseModel):
    analysis_id: str
    job_id: str
    score: float
    matched_requirements: list[str] = []
    missing_requirements: list[str] = []
    matched_preferred_skills: list[str] = []
    missing_preferred_skills: list[str] = []
    evidence_ids: list[str] = []
    evidence_map: dict[str, list[str]] = {}
    resume_suggestions: list[str] = []
    created_at: str = ""
    analysis_type: str = "keyword"
    keyword_score: float | None = None
    semantic_score: float | None = None
    semantic_evidence_ids: list[str] = []
    model_explanation: str = ""
    is_stale: bool = False
    invalidated_at: str = ""
    suggestion_cards: list[dict] = []
    risk_flags: list[str] = []


class MatchAnalysisEnhance(BaseModel):
    semantic_score: float
    semantic_evidence_ids: list[str] = []
    model_explanation: str = ""


class MatchFeedbackResponse(BaseModel):
    feedback_id: str
    analysis_id: str
    rating: str
    issue_type: str = ""
    comment: str = ""
    correction: str = ""
    created_at: str = ""


class MatchFeedbackCreate(BaseModel):
    analysis_id: str
    rating: str
    issue_type: str = ""
    comment: str = ""
    correction: str = ""


# ---- ResumeVersion ----

class ResumeVersionResponse(BaseModel):
    version_id: str
    job_id: str
    name: str
    content: str
    target_category: str = "project"
    fit_assessment: str = ""
    evidence_basis: str = ""
    gap_notes: str = ""
    created_at: str = ""


class ResumeVersionCreate(BaseModel):
    job_id: str
    name: str
    content: str
    target_category: str = "project"
    fit_assessment: str = ""
    evidence_basis: str = ""
    gap_notes: str = ""


# ---- ApplicationRecord ----

class ApplicationRecordResponse(BaseModel):
    application_id: str
    job_id: str
    status: str = "planned"
    analysis_id: str = ""
    resume_version: str = ""
    resume_version_id: str = ""
    submitted_at: str = ""
    notes: str = ""
    created_at: str = ""
    updated_at: str = ""


class ApplicationRecordCreate(BaseModel):
    job_id: str
    status: str = "planned"
    analysis_id: str = ""
    resume_version: str = ""
    resume_version_id: str = ""
    submitted_at: str = ""
    notes: str = ""


class ApplicationRecordUpdate(BaseModel):
    status: str
    resume_version: str = ""
    resume_version_id: str = ""
    submitted_at: str = ""
    notes: str = ""


# ---- Library (RAG) ----

class AskRequest(BaseModel):
    question: str
    top_k: int = 4


class SearchRequest(BaseModel):
    question: str
    top_k: int = 5


class TailorResumeRequest(BaseModel):
    job_id: str
    evidence_ids: list[str] = []
    target_category: str = "project"


# ---- Agent ----

class AgentRequest(BaseModel):
    message: str
    context: dict = {}
    max_iterations: int = 10


class AgentStepResponse(BaseModel):
    tool_name: str
    tool_input: dict
    tool_output: str
    call_id: str = ""
    latency_ms: int = 0
    error_message: str = ""


class AgentResponse(BaseModel):
    answer: str
    steps: list[AgentStepResponse] = []
    success: bool = True
    error: str = ""
    run_id: str = ""


class AgentMemoryResponse(BaseModel):
    memory_id: str
    memory_type: str
    content: str
    source: str = ""
    confidence: float = 1.0
    created_at: str = ""
    updated_at: str = ""


class AgentMemoryCreate(BaseModel):
    memory_type: str = "preference"
    content: str
    source: str = "manual"
    confidence: float = 1.0


class AgentRunResponse(BaseModel):
    run_id: str
    user_message: str
    final_answer: str = ""
    success: bool = True
    error: str = ""
    tool_call_count: int = 0
    latency_ms: int = 0
    model: str = ""
    context: dict = {}
    memory_snapshot: list[dict] = []
    created_at: str = ""


class AgentToolCallRecordResponse(BaseModel):
    call_id: str
    run_id: str
    tool_name: str
    tool_input: dict = {}
    tool_output: str = ""
    latency_ms: int = 0
    error_message: str = ""
    created_at: str = ""


# ---- Interview question bank ----

class InterviewQuestionResponse(BaseModel):
    question_id: str
    job_id: str = ""
    category: str = "technical"
    difficulty: str = "medium"
    question: str
    reference_points: list = []
    tags: list = []
    source: str = "manual"
    created_at: str = ""


class InterviewQuestionCreate(BaseModel):
    job_id: str = ""
    category: str = "technical"
    difficulty: str = "medium"
    question: str
    reference_points: list = []
    tags: list = []
    source: str = "manual"


class InterviewQuestionBatchCreate(BaseModel):
    role: str = ""
    interview_type: str = "technical"
    difficulty: str = "mixed"
    count: int = 5
    job_id: str = ""


# ---- Interview answers ----

class InterviewAnswerResponse(BaseModel):
    answer_id: str
    question_id: str
    answer: str
    self_rating: int = 0
    self_rating_tags: list = []
    ai_score: float | None = None
    ai_feedback: str = ""
    review_notes: str = ""
    created_at: str = ""


class InterviewAnswerCreate(BaseModel):
    question_id: str
    answer: str
    self_rating: int = 0
    self_rating_tags: list = []


class InterviewAnswerUpdate(BaseModel):
    review_notes: str | None = None
    ai_score: float | None = None
    ai_feedback: str | None = None
    self_rating: int | None = None


class AnswerEvaluateRequest(BaseModel):
    role: str = ""
    question: str
    answer: str


class AnswerEvaluateResponse(BaseModel):
    scores: dict = {}
    feedback: str = ""
    highlights: list = []
    improvements: list = []
    model_answer: str = ""


# ---- Mock interviews ----

class MockInterviewResponse(BaseModel):
    interview_id: str
    job_id: str = ""
    target_role: str = ""
    interview_type: str = "technical"
    status: str = "in_progress"
    question_ids: list = []
    current_index: int = 0
    dimension_scores: dict = {}
    total_score: float | None = None
    report: dict = {}
    summary: str = ""
    created_at: str = ""
    updated_at: str = ""


class MockInterviewCreate(BaseModel):
    job_id: str = ""
    target_role: str = ""
    interview_type: str = "technical"
    difficulty: str = "mixed"
    question_ids: list = []
    count: int = 3


class MockInterviewAnswerRequest(BaseModel):
    question: str
    answer: str


class MockInterviewAnswerResponse(BaseModel):
    turn: dict
    followup: str
    evaluation: dict
    is_last: bool
    report: dict | None = None


# ---- Application events ----

class ApplicationEventResponse(BaseModel):
    event_id: str
    application_id: str
    event_type: str = "status_change"
    payload: dict = {}
    note: str = ""
    created_at: str = ""


class ApplicationEventCreate(BaseModel):
    event_type: str = "status_change"
    payload: dict = {}
    note: str = ""


# ---- Voice interview ----

class VoiceAnswerRequest(BaseModel):
    question: str
    audio_base64: str
    audio_format: str = "wav"


class VoiceAnswerResponse(BaseModel):
    transcript: str = ""
    followup: str = ""
    answer_audio_base64: str = ""
    feedback_audio_base64: str = ""
    evaluation: dict | None = None
    is_last: bool = False
    report: dict | None = None
    degraded: bool = False


class VoiceSpeakRequest(BaseModel):
    text: str


# ---- Interviewer space ----

class InterviewerAuthRequest(BaseModel):
    passcode: str


class InterviewerSessionCreate(BaseModel):
    candidate_name: str = ""
    target_role: str = ""
    interview_type: str = "mixed"
    count: int = 5
    question_ids: list = []


class InterviewerTurnCreate(BaseModel):
    question: str
    answer: str = ""
    interviewer_score: float | None = None
    note: str = ""


class InterviewerScoreRequest(BaseModel):
    score: float
    note: str = ""


class InterviewerSessionResponse(BaseModel):
    interview_id: str
    candidate_name: str = ""
    target_role: str = ""
    interview_type: str = "mixed"
    status: str = "in_progress"
    mode: str = "interviewer"
    question_ids: list = []
    total_score: float | None = None
    summary: str = ""
    report: dict = {}
    created_at: str = ""
    updated_at: str = ""


# ---- Job radar ----

class RadarSettingsUpdate(BaseModel):
    keywords: list[str] = []
    sources: dict = {}
