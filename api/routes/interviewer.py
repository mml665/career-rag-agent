"""面试官空间路由：口令门禁、候选人概览、题库维护、结构化面试会话。

面试官与候选人共用同一份数据库，但通过 mode 字段区分会话归属；
所有面试官接口都要求携带口令派生 token（Header: X-Interviewer-Token）。
"""

import hashlib
import hmac
import os
from dataclasses import asdict

from fastapi import APIRouter, Depends, Header, HTTPException

from api.deps import get_career_store
from api.models import (
    AnswerEvaluateRequest,
    InterviewQuestionCreate,
    InterviewQuestionResponse,
    InterviewerScoreRequest,
    InterviewerSessionCreate,
    InterviewerSessionResponse,
    InterviewerTurnCreate,
)
from career_store import CareerStore

router = APIRouter()


def _passcode() -> str:
    return os.getenv("INTERVIEWER_PASSCODE", "interviewer2026")


def _token() -> str:
    return hashlib.sha256(("iv-space::" + _passcode()).encode("utf-8")).hexdigest()[:32]


def _auth(x_interviewer_token: str = Header(default="")) -> None:
    if not x_interviewer_token or not hmac.compare_digest(x_interviewer_token, _token()):
        raise HTTPException(status_code=401, detail="面试官口令无效，请重新验证。")


@router.post("/interviewer/auth")
def interviewer_auth(body: dict):
    """验证面试官口令，返回会话 token。"""
    if str(body.get("passcode", "")) != _passcode():
        raise HTTPException(status_code=401, detail="口令不正确。")
    return {"token": _token()}


@router.get("/interviewer/overview")
def interviewer_overview(store: CareerStore = Depends(get_career_store), _=Depends(_auth)):
    """候选人概览：官方面试会话 + 候选人自主练习 + 题库统计。"""
    official = store.list_mock_interviews(limit=200, mode="interviewer")
    practice = store.list_mock_interviews(limit=200, mode="candidate")
    questions = store.list_interview_questions()
    return {
        "official_sessions": [InterviewerSessionResponse(**_session_payload(s)) for s in official],
        "practice_sessions": [InterviewerSessionResponse(**_session_payload(s)) for s in practice],
        "question_stats": {
            "total": len(questions),
            "by_category": _count_by(questions, "category"),
            "by_difficulty": _count_by(questions, "difficulty"),
        },
    }


def _session_payload(s) -> dict:
    data = {
        "interview_id": s.interview_id,
        "candidate_name": getattr(s, "candidate_name", ""),
        "target_role": s.target_role,
        "interview_type": s.interview_type,
        "status": s.status,
        "mode": s.mode,
        "question_ids": s.question_ids,
        "total_score": s.total_score,
        "summary": s.summary,
        "report": s.report,
        "created_at": s.created_at,
        "updated_at": s.updated_at,
    }
    return data


def _count_by(items, attr: str) -> dict:
    counter: dict = {}
    for item in items:
        key = getattr(item, attr, "") or "unknown"
        counter[key] = counter.get(key, 0) + 1
    return counter


@router.get("/interviewer/interviews/{interview_id}")
def interviewer_interview_detail(
    interview_id: str,
    store: CareerStore = Depends(get_career_store),
    _=Depends(_auth),
):
    interview = store.get_mock_interview(interview_id)
    if not interview:
        raise HTTPException(status_code=404, detail="未找到该面试会话。")
    turns = store.list_mock_interview_turns(interview_id)
    return {
        **_session_payload(interview),
        "turns": [
            {
                "turn_id": t.turn_id,
                "step_index": t.step_index,
                "question": t.question,
                "answer": t.answer,
                "followups": t.followups,
                "scores": t.scores,
                "feedback": t.feedback,
                "highlights": t.highlights,
                "improvements": t.improvements,
                "created_at": t.created_at,
            }
            for t in turns
        ],
    }


# ---- 题库维护 ----


@router.get("/interviewer/questions", response_model=list[InterviewQuestionResponse])
def interviewer_list_questions(
    category: str = "",
    store: CareerStore = Depends(get_career_store),
    _=Depends(_auth),
):
    return store.list_interview_questions(category=category)


@router.post("/interviewer/questions", response_model=InterviewQuestionResponse)
def interviewer_add_question(
    body: InterviewQuestionCreate,
    store: CareerStore = Depends(get_career_store),
    _=Depends(_auth),
):
    return store.add_interview_question(
        question=body.question,
        job_id=body.job_id,
        category=body.category,
        difficulty=body.difficulty,
        reference_points=body.reference_points,
        tags=body.tags,
        source="interviewer",
    )


@router.delete("/interviewer/questions/{question_id}")
def interviewer_delete_question(
    question_id: str,
    store: CareerStore = Depends(get_career_store),
    _=Depends(_auth),
):
    deleted = store.delete_interview_question(question_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="未找到该题目。")
    return {"ok": True}


# ---- 结构化面试会话 ----


@router.post("/interviewer/sessions", response_model=InterviewerSessionResponse)
def interviewer_create_session(
    body: InterviewerSessionCreate,
    store: CareerStore = Depends(get_career_store),
    _=Depends(_auth),
):
    from interview_engine import InterviewEngine

    question_ids = list(body.question_ids)
    if not question_ids:
        # 从题库按类型抽题，不足时用 AI 生成补充
        bank = [
            q for q in store.list_interview_questions()
            if not body.target_role
            or body.target_role.lower() in (q.question or "").lower()
        ]
        picked = [q.question_id for q in bank[: body.count]]
        if len(picked) < body.count:
            engine = InterviewEngine()
            generated = engine.generate_questions(
                body.target_role or "软件工程师", body.interview_type, body.count - len(picked)
            )
            for item in generated:
                q = store.add_interview_question(
                    question=item["question"],
                    category=item.get("category", "technical"),
                    difficulty=item.get("difficulty", "medium"),
                    reference_points=item.get("reference_points", []),
                    source="interviewer_ai",
                )
                picked.append(q.question_id)
        question_ids = picked

    session = store.add_mock_interview(
        job_id="",
        target_role=body.target_role,
        interview_type=body.interview_type,
        question_ids=question_ids,
        mode="interviewer",
    )
    store.update_mock_interview(session.interview_id, candidate_name=body.candidate_name)
    return InterviewerSessionResponse(
        **_session_payload(store.get_mock_interview(session.interview_id))
    )


@router.post("/interviewer/sessions/{interview_id}/turns")
def interviewer_add_turn(
    interview_id: str,
    body: InterviewerTurnCreate,
    store: CareerStore = Depends(get_career_store),
    _=Depends(_auth),
):
    interview = store.get_mock_interview(interview_id)
    if not interview:
        raise HTTPException(status_code=404, detail="未找到该面试会话。")
    turns = store.list_mock_interview_turns(interview_id)
    scores = {"interviewer": body.interviewer_score} if body.interviewer_score is not None else {}
    turn = store.add_mock_interview_turn(
        interview_id,
        len(turns),
        body.question,
        body.answer,
        scores=scores,
        feedback=body.note,
    )
    store.update_mock_interview(
        interview_id, current_index=len(turns) + 1, status="in_progress"
    )
    return {
        "turn_id": turn.turn_id,
        "step_index": turn.step_index,
        "question": turn.question,
        "answer": turn.answer,
        "scores": turn.scores,
        "feedback": turn.feedback,
    }


@router.post("/interviewer/sessions/{interview_id}/turns/{turn_id}/score")
def interviewer_score_turn(
    interview_id: str,
    turn_id: str,
    body: InterviewerScoreRequest,
    store: CareerStore = Depends(get_career_store),
    _=Depends(_auth),
):
    updated = store.update_mock_interview_turn(
        turn_id,
        scores={"interviewer": body.score},
        feedback=body.note,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="未找到该轮问答。")

    # 重新汇总人工评分到会话总分
    turns = store.list_mock_interview_turns(interview_id)
    manual = [
        t.scores.get("interviewer")
        for t in turns
        if t.scores.get("interviewer") is not None
    ]
    total = round(sum(manual) / len(manual), 2) if manual else None
    store.update_mock_interview(interview_id, total_score=total)
    return {"turn_id": turn_id, "score": body.score, "session_total": total}


@router.post("/interviewer/sessions/{interview_id}/complete")
def interviewer_complete_session(
    interview_id: str,
    store: CareerStore = Depends(get_career_store),
    _=Depends(_auth),
):
    """结束面试：生成 AI 综合评估报告（人工分为主，AI 分为辅）。"""
    from interview_engine import InterviewEngine

    interview = store.get_mock_interview(interview_id)
    if not interview:
        raise HTTPException(status_code=404, detail="未找到该面试会话。")
    turns = store.list_mock_interview_turns(interview_id)
    if not turns:
        raise HTTPException(status_code=400, detail="会话内没有问答记录，无法生成报告。")

    engine = InterviewEngine()
    report = engine.build_report(
        interview.target_role or "候选人",
        [asdict(t) for t in turns],
    )
    manual = [
        t.scores.get("interviewer")
        for t in turns
        if t.scores.get("interviewer") is not None
    ]
    if manual:
        report["interviewer_avg"] = round(sum(manual) / len(manual), 2)
    report["candidate_name"] = getattr(interview, "candidate_name", "")

    updated = store.update_mock_interview(
        interview_id,
        status="completed",
        report=report,
        summary=report.get("summary", ""),
        total_score=report.get("interviewer_avg") or report.get("total_score"),
    )
    return _session_payload(updated)


@router.post("/interviewer/ai-evaluate")
def interviewer_ai_evaluate(
    body: AnswerEvaluateRequest,
    store: CareerStore = Depends(get_career_store),
    _=Depends(_auth),
):
    """AI 评分助手：面试官对某个回答拿不准时，让 AI 给个参考分。"""
    from interview_engine import InterviewEngine
    from api.models import AnswerEvaluateResponse

    engine = InterviewEngine()
    result = engine.evaluate(body.role or "", body.question, body.answer)
    return AnswerEvaluateResponse(**result)

