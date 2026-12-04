"""岗位雷达路由：订阅设置、抓取刷新、雷达池管理与入库。"""

from fastapi import APIRouter, Depends, HTTPException

from api.deps import get_career_store
from api.models import RadarSettingsUpdate
from career_store import CareerStore
from job_radar import JobRadar, SOURCES

router = APIRouter()


def _radar() -> JobRadar:
    if not hasattr(_radar, "_instance"):
        _radar._instance = JobRadar("data/job_radar.json")
    return _radar._instance


@router.get("/radar/sources")
def radar_sources():
    """可用数据源清单（供前端展示开关）。"""
    return [{"key": k, "label": v["label"], "url": v["url"]} for k, v in SOURCES.items()]


@router.get("/radar/settings")
def radar_settings():
    return _radar().settings


@router.put("/radar/settings")
def radar_update_settings(body: RadarSettingsUpdate):
    return _radar().update_settings(keywords=body.keywords, sources=body.sources)


@router.post("/radar/refresh")
def radar_refresh():
    """抓取所有启用源，关键词过滤 + URL 去重。"""
    return _radar().refresh()


@router.get("/radar/jobs")
def radar_jobs(status: str = "", keyword: str = ""):
    return {"items": _radar().list_items(status=status, keyword=keyword)}


@router.post("/radar/jobs/{item_id}/import")
def radar_import_job(item_id: str, store: CareerStore = Depends(get_career_store)):
    """把雷达池条目转入正式岗位库。"""
    item = _radar().get_item(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="未找到该雷达条目。")
    description = item.get("description") or item.get("title") or ""
    if len(description) < 50:
        raise HTTPException(
            status_code=400,
            detail="该条目描述过短，建议用「岗位库-快速导入」贴链接解析后再入库。",
        )
    job = store.add_job_posting(
        company=item.get("company") or item.get("source") or "未知公司",
        title=item.get("title") or "未知岗位",
        location=item.get("location") or "",
        raw_description=description,
        source_url=item.get("url") or "",
        required_skills=[str(t) for t in (item.get("tags") or [])[:6]],
    )
    _radar().set_status(item_id, "imported")
    return job


@router.delete("/radar/jobs/{item_id}")
def radar_ignore_job(item_id: str):
    deleted = _radar().remove_item(item_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="未找到该雷达条目。")
    return {"ok": True}
