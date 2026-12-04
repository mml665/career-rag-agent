"""工作区路由：数据导入导出、投递看板、Offer 对比、求职数据看板。"""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from datetime import datetime, timedelta
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse

from api.deps import get_career_store
from career_store import CareerStore

router = APIRouter()

EXPORT_TABLES = [
    "profile",
    "evidence",
    "jobs",
    "analyses",
    "feedback",
    "applications",
    "resume_versions",
    "interview_questions",
    "interview_answers",
    "mock_interviews",
    "application_events",
]


def _collect(store: CareerStore) -> dict:
    """导出全量业务数据。"""
    db = getattr(store, "_db", None)
    if db is None:
        raise HTTPException(status_code=400, detail="导入导出需要 SQLite 模式。")
    return {
        "version": "1.1",
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "profile": db.get_profile(),
        "evidence": db.list_evidence(),
        "jobs": db.list_jobs(),
        "analyses": db.list_analyses(),
        "feedback": db.list_match_feedback(),
        "applications": db.list_applications(),
        "resume_versions": db.list_versions(),
        "interview_questions": db.list_interview_questions(),
        "interview_answers": db.list_interview_answers(),
        "mock_interviews": db.list_mock_interviews(limit=1000),
        "application_events": db.list_application_events(),
    }


# ---- 导入导出 ----

@router.get("/workspace/export")
def export_all(store: CareerStore = Depends(get_career_store)):
    data = _collect(store)
    content = json.dumps(data, ensure_ascii=False, indent=2)
    return StreamingResponse(
        io.BytesIO(content.encode("utf-8")),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="career-agent-export.json"'},
    )


@router.post("/workspace/import")
async def import_all(
    file: UploadFile = File(...),
    store: CareerStore = Depends(get_career_store),
):
    """从 JSON 备份恢复数据。按主键去重，不覆盖已有记录。"""
    db = getattr(store, "_db", None)
    if db is None:
        raise HTTPException(status_code=400, detail="导入导出需要 SQLite 模式。")
    try:
        raw = await file.read()
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=400, detail="文件不是合法的 JSON。")

    inserted: dict[str, int] = {}
    # 直接走 SQL，按各表主键去重
    table_map = {
        "evidence": ("profile_evidence", "evidence_id"),
        "jobs": ("job_postings", "job_id"),
        "analyses": ("match_analyses", "analysis_id"),
        "feedback": ("match_feedback", "feedback_id"),
        "applications": ("applications", "application_id"),
        "resume_versions": ("resume_versions", "version_id"),
        "interview_questions": ("interview_questions", "question_id"),
        "interview_answers": ("interview_answers", "answer_id"),
        "mock_interviews": ("mock_interviews", "interview_id"),
        "application_events": ("application_events", "event_id"),
    }
    with db._connect() as conn:
        for key, (table, pk) in table_map.items():
            rows = data.get(key, [])
            if not isinstance(rows, list):
                continue
            count = 0
            for item in rows:
                if not isinstance(item, dict) or not item.get(pk):
                    continue
                try:
                    row = db._dict_to_row(table, item)
                    cols = list(row.keys())
                    placeholders = ", ".join(["?"] * len(cols))
                    conn.execute(
                        f"INSERT OR IGNORE INTO {table} ({', '.join(cols)}) VALUES ({placeholders})",
                        [row[c] for c in cols],
                    )
                    count += 1
                except Exception:
                    continue
            inserted[key] = count
        if isinstance(data.get("profile"), dict) and data["profile"]:
            try:
                db.save_profile(data["profile"])
                inserted["profile"] = 1
            except Exception:
                inserted["profile"] = 0
    return {"ok": True, "imported": inserted}


@router.get("/workspace/export/csv")
def export_applications_csv(store: CareerStore = Depends(get_career_store)):
    """投递数据导出为 CSV，便于表格工具查看。"""
    db = getattr(store, "_db", None)
    if db is None:
        raise HTTPException(status_code=400, detail="导出需要 SQLite 模式。")
    jobs = {j["job_id"]: j for j in db.list_jobs()}
    rows = db.list_applications()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["投递ID", "公司", "岗位", "状态", "投递时间", "简历版本", "备注"])
    for item in rows:
        job = jobs.get(item.get("job_id"), {})
        writer.writerow(
            [
                item.get("application_id", ""),
                job.get("company", ""),
                job.get("title", ""),
                item.get("status", ""),
                item.get("submitted_at", ""),
                item.get("resume_version", ""),
                item.get("notes", ""),
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        io.BytesIO(("\ufeff" + buf.getvalue()).encode("utf-8")),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="applications.csv"'},
    )


# ---- 投递看板 ----

@router.get("/workspace/kanban")
def kanban(store: CareerStore = Depends(get_career_store)):
    """按状态分组的投递看板，含逾期天数。"""
    db = getattr(store, "_db", None)
    if db is None:
        raise HTTPException(status_code=400, detail="看板需要 SQLite 模式。")
    jobs = {j["job_id"]: j for j in db.list_jobs()}
    analyses = {a["analysis_id"]: a for a in db.list_analyses()}
    today = datetime.now()
    columns: dict[str, list] = {}
    overdue = []
    for app in db.list_applications():
        job = jobs.get(app.get("job_id"), {})
        analysis = analyses.get(app.get("analysis_id"), {})
        submitted = app.get("submitted_at", "")
        days = None
        if submitted:
            try:
                days = (today - datetime.fromisoformat(submitted[:10])).days
            except ValueError:
                days = None
        card = {
            "application_id": app.get("application_id", ""),
            "job_id": app.get("job_id", ""),
            "company": job.get("company", ""),
            "title": job.get("title", ""),
            "location": job.get("location", ""),
            "status": app.get("status", "planned"),
            "score": analysis.get("score"),
            "submitted_at": submitted,
            "days_since_submitted": days,
            "resume_version": app.get("resume_version", ""),
            "notes": app.get("notes", ""),
        }
        columns.setdefault(card["status"], []).append(card)
        if days is not None and days >= 7 and card["status"] not in {"offer", "closed"}:
            overdue.append(card)
    return {"columns": columns, "overdue": overdue, "today": today.date().isoformat()}


@router.get("/workspace/calendar")
def calendar_events(store: CareerStore = Depends(get_career_store)):
    """日历视图：投递时间 + 面试轮次日期 + 跟进日期。"""
    db = getattr(store, "_db", None)
    if db is None:
        raise HTTPException(status_code=400, detail="日历需要 SQLite 模式。")
    jobs = {j["job_id"]: j for j in db.list_jobs()}
    apps = {a["application_id"]: a for a in db.list_applications()}
    events = []
    for app in apps.values():
        job = jobs.get(app.get("job_id"), {})
        if app.get("submitted_at"):
            events.append(
                {
                    "date": app["submitted_at"][:10],
                    "type": "submitted",
                    "title": f"投递 {job.get('company', '')} · {job.get('title', '')}",
                    "application_id": app["application_id"],
                }
            )
    for ev in db.list_application_events():
        app = apps.get(ev.get("application_id"), {})
        job = jobs.get(app.get("job_id"), {})
        payload = ev.get("payload") or {}
        date = payload.get("next_date") or payload.get("date") or ev.get("created_at", "")[:10]
        if not date:
            continue
        labels = {
            "interview": f"面试第{payload.get('round', 1)}轮",
            "follow_up": "跟进提醒",
            "offer": "Offer",
            "status_change": "状态变更",
            "note": "备注",
        }
        events.append(
            {
                "date": str(date)[:10],
                "type": ev.get("event_type", "note"),
                "title": f"{labels.get(ev.get('event_type'), ev.get('event_type'))} · {job.get('company', '')}",
                "application_id": ev.get("application_id", ""),
                "note": ev.get("note", ""),
            }
        )
    events.sort(key=lambda e: e["date"])
    return {"events": events}


# ---- Offer 对比 ----

@router.get("/workspace/offers")
def offers(store: CareerStore = Depends(get_career_store)):
    """汇总所有 offer 事件，做横向对比。"""
    db = getattr(store, "_db", None)
    if db is None:
        raise HTTPException(status_code=400, detail="Offer 对比需要 SQLite 模式。")
    jobs = {j["job_id"]: j for j in db.list_jobs()}
    apps = {a["application_id"]: a for a in db.list_applications()}
    rows = []
    for ev in db.list_application_events():
        if ev.get("event_type") != "offer":
            continue
        app = apps.get(ev.get("application_id"), {})
        job = jobs.get(app.get("job_id"), {})
        payload = ev.get("payload") or {}
        rows.append(
            {
                "application_id": ev.get("application_id", ""),
                "company": job.get("company", ""),
                "title": job.get("title", ""),
                "location": job.get("location", ""),
                "salary": payload.get("salary", ""),
                "start_date": payload.get("start_date", ""),
                "deadline": payload.get("deadline", ""),
                "note": ev.get("note", ""),
                "created_at": ev.get("created_at", ""),
            }
        )
    return {"offers": rows}


# ---- 求职数据看板 ----

@router.get("/workspace/dashboard")
def dashboard(store: CareerStore = Depends(get_career_store)):
    """求职漏斗、趋势与采纳率统计。"""
    db = getattr(store, "_db", None)
    if db is None:
        raise HTTPException(status_code=400, detail="看板需要 SQLite 模式。")

    applications = db.list_applications()
    jobs = db.list_jobs()
    analyses = db.list_analyses()
    feedback = db.list_match_feedback()
    interviews = db.list_mock_interviews(limit=1000)
    runs = db.list_agent_runs(limit=1000)

    funnel = dict(Counter(a.get("status", "planned") for a in applications))
    scores = [a.get("score", 0) for a in analyses if a.get("score") is not None]
    avg_score = round(sum(scores) / len(scores), 2) if scores else 0

    rating_counts = dict(Counter(f.get("rating", "") for f in feedback))
    total_fb = sum(rating_counts.values())
    accurate = rating_counts.get("accurate", 0)
    adoption = round(accurate / total_fb * 100, 1) if total_fb else None

    interview_scores = [
        m.get("total_score") for m in interviews if m.get("total_score") is not None
    ]
    avg_interview = (
        round(sum(interview_scores) / len(interview_scores), 2)
        if interview_scores
        else None
    )

    daily = dict(Counter(a.get("created_at", "")[:10] for a in applications if a.get("created_at")))
    trend = [
        {"date": d, "count": c} for d, c in sorted(daily.items())
    ]

    return {
        "summary": {
            "jobs": len(jobs),
            "applications": len(applications),
            "analyses": len(analyses),
            "interviews": len(interviews),
            "avg_match_score": avg_score,
            "avg_interview_score": avg_interview,
            "feedback_adoption_rate": adoption,
        },
        "funnel": funnel,
        "feedback_distribution": rating_counts,
        "trend": trend[-30:],
        "agent_runs": len(runs),
        "agent_success_rate": (
            round(sum(1 for r in runs if r.get("success")) / len(runs) * 100, 1)
            if runs
            else None
        ),
    }
