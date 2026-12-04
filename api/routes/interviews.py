"""面试功能路由：题库、作答记录、AI 评估、模拟面试与实时提词。"""

import base64
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException

from api.deps import get_career_store
from api.models import (
    AnswerEvaluateRequest,
    AnswerEvaluateResponse,
    ApplicationEventCreate,
    ApplicationEventResponse,
    InterviewAnswerCreate,
    InterviewAnswerResponse,
    InterviewAnswerUpdate,
    InterviewQuestionBatchCreate,
    InterviewQuestionCreate,
    InterviewQuestionResponse,
    MockInterviewAnswerRequest,
    MockInterviewAnswerResponse,
    MockInterviewCreate,
    MockInterviewResponse,
    LiveAssistRequest,
    VoiceAnswerRequest,
    VoiceAnswerResponse,
    VoiceSpeakRequest,
)
from career_store import CareerStore
from interview_engine import InterviewEngine
from voice_engine import VoiceEngine, make_data_uri

router = APIRouter()

_engine = InterviewEngine()
_voice_engine = VoiceEngine()


def _evidence_context(store: CareerStore, limit: int = 8) -> str:
    """拼接已验证的履历证据，供面试官围绕项目深挖。"""
    try:
        evidence = [
            item
            for item in store.list_profile_evidence()
            if getattr(item, "verified", True)
        ][:limit]
    except Exception:
        return ""
    lines = []
    for item in evidence:
        title = getattr(item, "title", "") or getattr(item, "category", "")
        content = getattr(item, "content", "")
        if content:
            lines.append(f"- [{title}] {content[:160]}")
    return "\n".join(lines)


# ---- 面试题库 ----

@router.get("/interview/questions", response_model=list[InterviewQuestionResponse])
def list_interview_questions(
    job_id: str = "",
    category: str = "",
    store: CareerStore = Depends(get_career_store),
):
    return store.list_interview_questions(job_id, category)


@router.post("/interview/questions/generate", response_model=list[InterviewQuestionResponse])
def generate_interview_questions(
    body: InterviewQuestionBatchCreate,
    store: CareerStore = Depends(get_career_store),
):
    role = body.role
    if not role and body.job_id:
        job = next(
            (j for j in store.list_job_postings() if j.job_id == body.job_id), None
        )
        role = job.title if job else ""
    items = _engine.generate_questions(role, body.interview_type, body.count, body.difficulty)
    created = []
    for item in items:
        created.append(
            store.add_interview_question(
                question=item["question"],
                job_id=body.job_id,
                category=item.get("category", "technical"),
                difficulty=item.get("difficulty", "medium"),
                reference_points=item.get("reference_points", []),
                source="ai",
            )
        )
    return created


@router.post("/interview/questions", response_model=InterviewQuestionResponse)
def add_interview_question(
    body: InterviewQuestionCreate,
    store: CareerStore = Depends(get_career_store),
):
    return store.add_interview_question(
        question=body.question,
        job_id=body.job_id,
        category=body.category,
        difficulty=body.difficulty,
        reference_points=body.reference_points,
        tags=body.tags,
        source=body.source,
    )


@router.delete("/interview/questions/{question_id}")
def delete_interview_question(
    question_id: str, store: CareerStore = Depends(get_career_store)
):
    if not store.delete_interview_question(question_id):
        raise HTTPException(status_code=404, detail="未找到该面试题。")
    return {"ok": True}


# ---- 作答记录 ----

@router.get("/interview/answers", response_model=list[InterviewAnswerResponse])
def list_interview_answers(
    question_id: str = "", store: CareerStore = Depends(get_career_store)
):
    return store.list_interview_answers(question_id)


@router.post("/interview/answers", response_model=InterviewAnswerResponse)
def add_interview_answer(
    body: InterviewAnswerCreate, store: CareerStore = Depends(get_career_store)
):
    try:
        return store.add_interview_answer(
            question_id=body.question_id,
            answer=body.answer,
            self_rating=body.self_rating,
            self_rating_tags=body.self_rating_tags,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/interview/answers/{answer_id}", response_model=InterviewAnswerResponse)
def update_interview_answer(
    answer_id: str,
    body: InterviewAnswerUpdate,
    store: CareerStore = Depends(get_career_store),
):
    result = store.update_interview_answer(
        answer_id,
        review_notes=body.review_notes,
        ai_score=body.ai_score,
        ai_feedback=body.ai_feedback,
        self_rating=body.self_rating,
    )
    if not result:
        raise HTTPException(status_code=404, detail="未找到该作答记录。")
    return result


@router.delete("/interview/answers/{answer_id}")
def delete_interview_answer(
    answer_id: str, store: CareerStore = Depends(get_career_store)
):
    if not store.delete_interview_answer(answer_id):
        raise HTTPException(status_code=404, detail="未找到该作答记录。")
    return {"ok": True}


@router.post("/interview/evaluate", response_model=AnswerEvaluateResponse)
def evaluate_answer(body: AnswerEvaluateRequest):
    return _engine.evaluate(body.role, body.question, body.answer)


# ---- 模拟面试 ----

@router.get("/interview/mock", response_model=list[MockInterviewResponse])
def list_mock_interviews(store: CareerStore = Depends(get_career_store)):
    return store.list_mock_interviews()


@router.get("/interview/stats")
def interview_stats(store: CareerStore = Depends(get_career_store)):
    """跨会话成长趋势报告（对标 JobACE 的能力成长曲线）。"""
    interviews = [
        item
        for item in store.list_mock_interviews(limit=100)
        if item.status == "completed"
    ]
    interviews.sort(key=lambda item: item.updated_at or item.created_at)
    dimensions = ["content", "logic", "evidence", "relevance"]

    trend = []
    for item in interviews:
        report = item.report or {}
        trend.append(
            {
                "interview_id": item.interview_id,
                "target_role": item.target_role,
                "interview_type": item.interview_type,
                "date": (item.updated_at or item.created_at)[:10],
                "total_score": item.total_score,
                "dimension_scores": report.get("dimension_scores")
                or item.dimension_scores,
            }
        )

    # 各维度累计均分与短板定位
    dim_totals = {key: [] for key in dimensions}
    for session in trend:
        scores = session["dimension_scores"] or {}
        for key in dimensions:
            if scores.get(key) is not None:
                dim_totals[key].append(float(scores[key]))
    dim_avg = {
        key: round(sum(values) / len(values), 2)
        for key, values in dim_totals.items()
        if values
    }
    weakest = min(dim_avg, key=dim_avg.get) if dim_avg else ""

    # 分类型均分
    type_scores: dict[str, list[float]] = {}
    for session in trend:
        if session["total_score"] is not None:
            type_scores.setdefault(session["interview_type"], []).append(
                float(session["total_score"])
            )

    return {
        "sessions": len(trend),
        "latest_total_score": trend[-1]["total_score"] if trend else None,
        "score_change": (
            round(float(trend[-1]["total_score"]) - float(trend[0]["total_score"]), 2)
            if len(trend) >= 2
            and trend[0]["total_score"] is not None
            and trend[-1]["total_score"] is not None
            else None
        ),
        "trend": trend,
        "dimension_averages": dim_avg,
        "weakest_dimension": weakest,
        "weakest_hint": (
            {
                "content": "内容质量偏弱：回答多泛泛而谈，建议补充具体事例与数据。",
                "logic": "逻辑表达偏弱：建议用 STAR/结论先行结构组织回答。",
                "evidence": "证据支撑偏弱：回答缺少量化结果与个人贡献细节。",
                "relevance": "岗位相关性偏弱：回答未贴合 JD 关键能力，建议先做匹配分析。",
            }.get(weakest, "")
        ),
        "type_averages": {
            key: round(sum(values) / len(values), 2)
            for key, values in type_scores.items()
            if values
        },
    }


@router.post("/interview/mock", response_model=MockInterviewResponse)
def create_mock_interview(
    body: MockInterviewCreate, store: CareerStore = Depends(get_career_store)
):
    role = body.target_role
    if not role and body.job_id:
        job = next(
            (j for j in store.list_job_postings() if j.job_id == body.job_id), None
        )
        role = job.title if job else ""

    question_ids = list(body.question_ids)
    if not question_ids:
        generated = _engine.generate_questions(
            role, body.interview_type, body.count, body.difficulty
        )
        for item in generated:
            record = store.add_interview_question(
                question=item["question"],
                job_id=body.job_id,
                category=item.get("category", "technical"),
                difficulty=item.get("difficulty", "medium"),
                reference_points=item.get("reference_points", []),
                source="mock",
            )
            question_ids.append(record.question_id)

    return store.add_mock_interview(
        job_id=body.job_id,
        target_role=role or body.target_role,
        interview_type=body.interview_type,
        question_ids=question_ids,
    )


@router.get("/interview/mock/{interview_id}", response_model=MockInterviewResponse)
def get_mock_interview(
    interview_id: str, store: CareerStore = Depends(get_career_store)
):
    result = store.get_mock_interview(interview_id)
    if not result:
        raise HTTPException(status_code=404, detail="未找到该模拟面试。")
    return result


@router.get("/interview/mock/{interview_id}/turns")
def get_mock_interview_turns(
    interview_id: str, store: CareerStore = Depends(get_career_store)
):
    return store.list_mock_interview_turns(interview_id)


@router.post(
    "/interview/mock/{interview_id}/answer",
    response_model=MockInterviewAnswerResponse,
)
def answer_mock_interview(
    interview_id: str,
    body: MockInterviewAnswerRequest,
    store: CareerStore = Depends(get_career_store),
):
    interview = store.get_mock_interview(interview_id)
    if not interview:
        raise HTTPException(status_code=404, detail="未找到该模拟面试。")
    if interview.status != "in_progress":
        raise HTTPException(status_code=400, detail="该模拟面试已结束。")

    step = interview.current_index
    evaluation = _engine.evaluate(interview.target_role, body.question, body.answer)
    followup = _engine.generate_followup(
        interview.target_role,
        body.question,
        body.answer,
        evidence_context=_evidence_context(store),
    )

    turn = store.add_mock_interview_turn(
        interview_id=interview_id,
        step_index=step,
        question=body.question,
        answer=body.answer,
        followups=[followup],
        scores=evaluation["scores"],
        feedback=evaluation["feedback"],
        highlights=evaluation["highlights"],
        improvements=evaluation["improvements"],
    )

    is_last = step >= len(interview.question_ids) - 1
    report = None
    if is_last:
        turns_data = [
            {
                "question": t.question,
                "answer": t.answer,
                "scores": t.scores,
                "feedback": t.feedback,
            }
            for t in store.list_mock_interview_turns(interview_id)
        ]
        report = _engine.build_report(interview.target_role, turns_data)
        store.update_mock_interview(
            interview_id,
            status="completed",
            current_index=step + 1,
            dimension_scores=report["dimension_scores"],
            total_score=report["total_score"],
            report=report,
            summary=report["summary"],
        )
    else:
        store.update_mock_interview(interview_id, current_index=step + 1)

    return {
        "turn": asdict(turn),
        "followup": followup,
        "evaluation": evaluation,
        "is_last": is_last,
        "report": report,
    }


@router.delete("/interview/mock/{interview_id}")
def delete_mock_interview(
    interview_id: str, store: CareerStore = Depends(get_career_store)
):
    if not store.delete_mock_interview(interview_id):
        raise HTTPException(status_code=404, detail="未找到该模拟面试。")
    return {"ok": True}


# ---- 投递事件 ----

@router.get(
    "/applications/{application_id}/events",
    response_model=list[ApplicationEventResponse],
)
def list_application_events(
    application_id: str, store: CareerStore = Depends(get_career_store)
):
    return store.list_application_events(application_id)


@router.post(
    "/applications/{application_id}/events",
    response_model=ApplicationEventResponse,
)
def add_application_event(
    application_id: str,
    body: ApplicationEventCreate,
    store: CareerStore = Depends(get_career_store),
):
    try:
        return store.add_application_event(
            application_id=application_id,
            event_type=body.event_type,
            payload=body.payload,
            note=body.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/applications/events/{event_id}")
def delete_application_event(
    event_id: str, store: CareerStore = Depends(get_career_store)
):
    if not store.delete_application_event(event_id):
        raise HTTPException(status_code=404, detail="未找到该事件。")
    return {"ok": True}


# ---- 语音面试（Omni 全模态） ----

@router.post("/interview/voice/speak")
def voice_speak(body: VoiceSpeakRequest):
    """把一段文字转成语音（用于面试官语音播报题目）。"""
    result = _voice_engine.ask(body.text, with_audio=True)
    return {
        "audio_base64": result.audio_base64,
        "text": result.text or body.text,
        "degraded": not result.has_audio,
    }


@router.post("/interview/voice/transcribe")
def voice_transcribe(body: VoiceAnswerRequest):
    """仅把语音转成文字，不做评分。"""
    data_uri = body.audio_base64
    if not data_uri.startswith("data:"):
        data_uri = make_data_uri(
            __import__("base64").b64decode(body.audio_base64), body.audio_format
        )
    text = _voice_engine.transcribe(data_uri)
    return {"text": text, "degraded": not bool(text)}


@router.post(
    "/interview/mock/{interview_id}/voice-answer",
    response_model=VoiceAnswerResponse,
)
def voice_answer_mock_interview(
    interview_id: str,
    body: VoiceAnswerRequest,
    store: CareerStore = Depends(get_career_store),
):
    """语音作答一轮模拟面试：转写 → 评分 → 追问 → 语音反馈。"""
    interview = store.get_mock_interview(interview_id)
    if not interview:
        raise HTTPException(status_code=404, detail="未找到该模拟面试。")
    if interview.status != "in_progress":
        raise HTTPException(status_code=400, detail="该模拟面试已结束。")

    data_uri = body.audio_base64
    if not data_uri.startswith("data:"):
        data_uri = make_data_uri(
            __import__("base64").b64decode(body.audio_base64), body.audio_format
        )

    # 1) 用 Omni 把语音转成文字（精简提示词，要求原样转写）
    voice_result = _voice_engine.ask(
        "请原样转写这段面试回答的文字内容，不要总结、不要补充、不要评价。",
        audio_data_uri=data_uri,
        audio_format=body.audio_format,
        with_audio=False,
    )
    transcript = voice_result.text.strip()
    if not transcript:
        return VoiceAnswerResponse(degraded=True)

    # 2) 复用现有评分与深挖追问逻辑
    step = interview.current_index
    evaluation = _engine.evaluate(interview.target_role, body.question, transcript)
    followup = _engine.generate_followup(
        interview.target_role,
        body.question,
        transcript,
        evidence_context=_evidence_context(store),
    )

    turn = store.add_mock_interview_turn(
        interview_id=interview_id,
        step_index=step,
        question=body.question,
        answer=transcript,
        followups=[followup],
        scores=evaluation["scores"],
        feedback=evaluation["feedback"],
        highlights=evaluation["highlights"],
        improvements=evaluation["improvements"],
    )

    # 3) 把追问用 Omni 播报成语音
    feedback_audio = _voice_engine.ask(
        f"你是面试官。请对候选人的回答做简短点评，然后提出这个追问：{followup}",
        with_audio=True,
    )

    is_last = step >= len(interview.question_ids) - 1
    report = None
    if is_last:
        turns_data = [
            {
                "question": t.question,
                "answer": t.answer,
                "scores": t.scores,
                "feedback": t.feedback,
            }
            for t in store.list_mock_interview_turns(interview_id)
        ]
        report = _engine.build_report(interview.target_role, turns_data)
        store.update_mock_interview(
            interview_id,
            status="completed",
            current_index=step + 1,
            dimension_scores=report["dimension_scores"],
            total_score=report["total_score"],
            report=report,
            summary=report["summary"],
        )
    else:
        store.update_mock_interview(interview_id, current_index=step + 1)

    return VoiceAnswerResponse(
        transcript=transcript,
        followup=followup,
        answer_audio_base64=feedback_audio.audio_base64,
        evaluation=evaluation,
        is_last=is_last,
        report=report,
    )


# ---- 实时面试提词器（对标 CoPilot Interview Live Mode） ----

@router.post("/interview/live-assist")
def live_assist(body: LiveAssistRequest, store: CareerStore = Depends(get_career_store)):
    """输入或说出面试官的问题，即时返回可口述的回答要点（RAG 证据支撑）。"""
    question = body.question.strip()
    transcript = ""
    if body.audio_base64:
        data_uri = body.audio_base64
        if not data_uri.startswith("data:"):
            data_uri = make_data_uri(
                base64.b64decode(body.audio_base64), body.audio_format
            )
        transcript = _voice_engine.transcribe(data_uri).strip()
        if transcript and not question:
            question = transcript
    if not question:
        raise HTTPException(status_code=400, detail="请输入或说出面试官的问题。")

    role = body.role
    if not role and body.job_id:
        job = next(
            (j for j in store.list_job_postings() if j.job_id == body.job_id), None
        )
        role = job.title if job else ""

    # 证据上下文：履历证据 + 资料库 RAG 检索
    context = _evidence_context(store)
    rag_sources: list[dict] = []
    try:
        from api.deps import get_rag_assistant

        rag = get_rag_assistant()
        for item in rag.search(question, top_k=4):
            if item.get("accepted"):
                rag_sources.append(
                    {
                        "source": item.get("source"),
                        "section": item.get("section_title"),
                        "score": item.get("score"),
                    }
                )
                content = str(item.get("content", ""))[:200].replace("\n", " ")
                context += f"\n- [资料·{item.get('source')}] {content}"
    except Exception:
        # 资料库不可用时仅用履历证据，不阻塞提词
        pass

    outline = _engine.live_assist(role, question, context)
    return {"question": question, "transcript": transcript, "sources": rag_sources, **outline}
