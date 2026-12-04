from fastapi import APIRouter, Depends, HTTPException

from api.deps import get_career_store
from api.models import (
    ApplicationRecordCreate,
    ApplicationRecordResponse,
    ApplicationRecordUpdate,
)
from career_store import CareerStore

router = APIRouter()


@router.get("/applications", response_model=list[ApplicationRecordResponse])
def list_applications(store: CareerStore = Depends(get_career_store)):
    return store.list_applications()


@router.get("/applications/follow-ups")
def pending_followups(
    days: int = 7, store: CareerStore = Depends(get_career_store)
):
    """待处理的投递跟进提醒（含逾期与未来 days 天内到期）。"""
    return store.pending_followups(days=days)


@router.post("/applications", response_model=ApplicationRecordResponse)
def add_application(
    body: ApplicationRecordCreate, store: CareerStore = Depends(get_career_store)
):
    return store.add_application(**body.model_dump())


@router.put("/applications/{application_id}", response_model=ApplicationRecordResponse)
def update_application(
    application_id: str,
    body: ApplicationRecordUpdate,
    store: CareerStore = Depends(get_career_store),
):
    return store.update_application(application_id, **body.model_dump())


@router.delete("/applications/{application_id}")
def delete_application(application_id: str, store: CareerStore = Depends(get_career_store)):
    deleted = store.delete_application(application_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="未找到需要删除的投递记录。")
    return {"ok": True}


@router.post("/applications/{application_id}/cover-letter")
def generate_cover_letter(
    application_id: str, store: CareerStore = Depends(get_career_store)
):
    """为该投递生成求职信 + 跟进邮件草稿，并存入投递事件时间线。"""
    application = next(
        (a for a in store.list_applications() if a.application_id == application_id),
        None,
    )
    if not application:
        raise HTTPException(status_code=404, detail="未找到该投递记录。")

    job = next(
        (j for j in store.list_job_postings() if j.job_id == application.job_id), None
    ) if application.job_id else None

    # 汇总候选侧材料：匹配的简历版本 + 履历证据
    evidence_parts: list[str] = []
    for version in store.list_resume_versions(job_id=application.job_id or ""):
        evidence_parts.append(f"- [简历版本·{version.name if hasattr(version, 'name') else ''}] {version.content[:400]}")
    for item in store.list_profile_evidence():
        if getattr(item, "verified", True):
            title = getattr(item, "title", "") or getattr(item, "category", "")
            evidence_parts.append(f"- [{title}] {getattr(item, 'content', '')[:200]}")

    from interview_engine import InterviewEngine

    result = InterviewEngine().cover_letter(
        company=job.company if job else "",
        title=job.title if job else "",
        jd_digest=(job.raw_description[:1500] if job else ""),
        evidence="\n".join(evidence_parts),
    )
    event = store.add_application_event(
        application_id=application_id,
        event_type="cover_letter",
        payload={
            "content": result["cover_letter"],
            "email": result["followup_email"],
        },
        note="AI 生成求职信与跟进邮件",
    )
    return {
        "cover_letter": result["cover_letter"],
        "followup_email": result["followup_email"],
        "event": event,
    }
