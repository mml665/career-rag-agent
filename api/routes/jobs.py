"""岗位路由：JD 管理 + 岗位导入 + ATS 关键词缺口报告（对标 Jobscan/Teal）。"""

import re

from fastapi import APIRouter, Depends, HTTPException

import job_import
from api.deps import get_career_store
from api.models import JobImportRequest, JobPostingCreate, JobPostingResponse
from career_store import CareerStore

router = APIRouter()


@router.get("/jobs", response_model=list[JobPostingResponse])
def list_jobs(store: CareerStore = Depends(get_career_store)):
    return store.list_job_postings()


@router.post("/jobs", response_model=JobPostingResponse)
def add_job(body: JobPostingCreate, store: CareerStore = Depends(get_career_store)):
    return store.add_job_posting(**body.model_dump())


@router.post("/jobs/import", response_model=JobPostingResponse)
def import_job(body: JobImportRequest, store: CareerStore = Depends(get_career_store)):
    """粘贴 JD 或贴招聘页 URL，解析为结构化岗位并入库。"""
    text = body.text.strip()
    source_url = body.url.strip()
    if source_url:
        try:
            fetched = job_import.fetch_url_text(source_url)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"抓取网页失败：{exc}")
        if not fetched.strip():
            raise HTTPException(status_code=400, detail="网页未能提取到正文内容。")
        text = f"{fetched}\n\n{text}".strip() if text else fetched
    if not text:
        raise HTTPException(status_code=400, detail="请提供 JD 文本或招聘页 URL。")

    try:
        parsed = job_import.parse_jd_text(text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return store.add_job_posting(
        company=parsed["company"],
        title=parsed["title"],
        location=parsed["location"],
        raw_description=parsed["raw_description"],
        source_url=source_url,
        required_skills=parsed["required_skills"],
        preferred_skills=parsed["preferred_skills"],
    )


@router.delete("/jobs/{job_id}")
def delete_job(job_id: str, store: CareerStore = Depends(get_career_store)):
    deleted = store.delete_job_posting(job_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="未找到需要删除的岗位。")
    return {"ok": True}

# ATS 扫描时用来从 JD 中抽取候选关键词的停用词
_STOPWORDS = {
    "的", "与", "和", "及", "或", "等", "了", "在", "是", "有", "对", "为", "并",
    "熟悉", "了解", "掌握", "具备", "熟练", "优先", "加分", "相关", "经验",
    "能力", "工作", "岗位", "要求", "职责", "负责", "参与", "以及", "能够",
    "the", "and", "for", "with", "you", "are", "will", "our", "plus",
}


def _jd_keywords(job, limit: int = 20) -> list[str]:
    """从 JD 结构化字段与原文中抽取关键词，按出现频次排序。"""
    counts: dict[str, int] = {}

    def add(word: str, weight: int = 1) -> None:
        word = word.strip()
        if not word or word.lower() in _STOPWORDS or len(word) < 2:
            return
        counts[word] = counts.get(word, 0) + weight

    # 结构化字段权重更高（它们通常就是 HR 圈出的硬性要求）
    for skill in list(job.required_skills) * 3 + list(job.preferred_skills):
        add(skill, 2)
    # 从原文抽取英文/技术词与短语
    for token in re.findall(
        r"[A-Za-z][A-Za-z0-9.+#/\-]{1,24}|[\u4e00-\u9fff]{2,6}", job.raw_description
    ):
        if re.fullmatch(r"[\u4e00-\u9fff]{2,6}", token):
            # 中文短词按整词计入，若含停用词则跳过
            if any(stop in token for stop in _STOPWORDS):
                continue
        add(token)
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    return [word for word, _ in ranked[:limit]]


def _candidate_text(store: CareerStore, job_id: str) -> str:
    """汇总候选侧文本：该岗位的简历版本 + 履历证据。"""
    parts: list[str] = []
    for version in store.list_resume_versions(job_id=job_id):
        parts.append(version.content)
    for item in store.list_profile_evidence():
        if getattr(item, "verified", True):
            parts.append(f"{getattr(item, 'title', '')} {getattr(item, 'content', '')}")
    return "\n".join(parts).casefold()


@router.get("/jobs/{job_id}/ats-report")
def ats_report(job_id: str, store: CareerStore = Depends(get_career_store)):
    """ATS 关键词缺口报告：JD 关键词 vs 简历/证据命中情况。"""
    job = next(
        (item for item in store.list_job_postings() if item.job_id == job_id), None
    )
    if not job:
        raise HTTPException(status_code=404, detail="未找到该岗位。")

    haystack = _candidate_text(store, job_id)
    keywords = _jd_keywords(job)
    scanned = []
    for word in keywords:
        hit = word.casefold() in haystack
        scanned.append(
            {
                "keyword": word,
                "matched": hit,
                "required": word in list(job.required_skills) + list(job.preferred_skills),
            }
        )
    matched = [item["keyword"] for item in scanned if item["matched"]]
    missing = [item["keyword"] for item in scanned if not item["matched"]]
    coverage = round(len(matched) / len(scanned), 4) if scanned else 0.0

    suggestions = [
        f"在简历项目描述中补充关键词「{word}」的真实使用场景（不得编造）。"
        for word in missing[:6]
    ]
    if coverage < 0.5:
        suggestions.append(
            "整体覆盖率偏低：优先围绕 required_skills 重写项目要点，再补 preferred_skills。"
        )

    return {
        "job_id": job_id,
        "company": job.company,
        "title": job.title,
        "total_keywords": len(scanned),
        "matched_keywords": matched,
        "missing_keywords": missing,
        "coverage_score": coverage,
        "details": scanned,
        "suggestions": suggestions,
    }
