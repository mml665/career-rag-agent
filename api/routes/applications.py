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


@router.get("/applications/{application_id}/package")
def application_package(
    application_id: str, store: CareerStore = Depends(get_career_store)
):
    """半自动投递包：岗位信息 + 匹配简历版本 + 求职信 + 跟进邮件 + 投递清单。

    求职信优先复用最近一次生成的事件（不重复调 LLM）；没有时才新生成并存事件。
    """
    application = next(
        (a for a in store.list_applications() if a.application_id == application_id),
        None,
    )
    if not application:
        raise HTTPException(status_code=404, detail="未找到该投递记录。")

    job = next(
        (j for j in store.list_job_postings() if j.job_id == application.job_id), None
    ) if application.job_id else None

    matched_versions = store.list_resume_versions(job_id=application.job_id or "")
    resume_payload = []
    for version in matched_versions:
        resume_payload.append(
            {
                "version_id": version.version_id,
                "name": getattr(version, "name", "") or "简历版本",
                "content": getattr(version, "content", ""),
                "updated_at": getattr(version, "updated_at", ""),
            }
        )

    events = store.list_application_events(application_id)
    letter_events = [e for e in events if e.event_type == "cover_letter"]
    if letter_events:
        latest = letter_events[0]
        cover_letter = latest.payload.get("content", "")
        followup_email = latest.payload.get("email", "")
        letter_source = "cached"
    else:
        evidence_parts: list[str] = []
        for item in store.list_profile_evidence():
            if getattr(item, "verified", True):
                title = getattr(item, "title", "") or getattr(item, "category", "")
                evidence_parts.append(
                    f"- [{title}] {getattr(item, 'content', '')[:200]}"
                )
        from interview_engine import InterviewEngine

        result = InterviewEngine().cover_letter(
            company=job.company if job else "",
            title=job.title if job else "",
            jd_digest=(job.raw_description[:1500] if job else ""),
            evidence="\n".join(evidence_parts),
        )
        cover_letter = result["cover_letter"]
        followup_email = result["followup_email"]
        store.add_application_event(
            application_id=application_id,
            event_type="cover_letter",
            payload={"content": cover_letter, "email": followup_email},
            note="投递包自动生成求职信",
        )
        letter_source = "generated"

    checklist = [
        {"item": "确认简历版本与岗位要求匹配", "done": bool(resume_payload)},
        {"item": "检查求职信中的公司名与岗位名", "done": False},
        {"item": "在招聘网站完成投递动作", "done": False},
        {"item": "投递后回来把状态改为「已投递」以触发跟进提醒", "done": False},
    ]

    return {
        "job": {
            "company": job.company if job else "",
            "title": job.title if job else "",
            "location": job.location if job else "",
            "source_url": job.source_url if job else "",
        },
        "resume_versions": resume_payload,
        "cover_letter": cover_letter,
        "followup_email": followup_email,
        "letter_source": letter_source,
        "checklist": checklist,
    }
