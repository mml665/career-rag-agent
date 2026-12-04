"""岗位雷达：从开放数据源聚合远程/技术岗位，关键词过滤后入雷达池。

覆盖源（均为公开 API/RSS，无需登录）：
- RemoteOK：https://remoteok.com/api（JSON）
- We Work Remotely：https://weworkremotely.com/categories/remote-programming-jobs.rss
- V2EX 招聘节点：https://www.v2ex.com/feed/tab/jobs.xml

国内主流招聘站（BOSS/智联/拉勾）反爬严格且无开放接口，不做自动抓取，
请继续使用「岗位库-快速导入」的粘贴 JD / 贴链接解析通道。

数据落盘 data/job_radar.json，条目去重键为来源 URL。
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import requests

DEFAULT_SETTINGS = {
    "keywords": ["python", "ai", "llm", "backend", "rag"],
    "sources": {"remoteok": True, "weworkremotely": True, "v2ex": True},
}

SOURCES = {
    "remoteok": {
        "label": "RemoteOK",
        "url": "https://remoteok.com/api",
        "type": "json",
    },
    "weworkremotely": {
        "label": "We Work Remotely",
        "url": "https://weworkremotely.com/categories/remote-programming-jobs.rss",
        "type": "rss",
    },
    "v2ex": {
        "label": "V2EX 招聘",
        "url": "https://www.v2ex.com/feed/tab/jobs.xml",
        "type": "rss",
    },
}

TAG_RE = re.compile(r"<[^>]+>")
TIMEOUT = 15


def _strip_html(text: str, limit: int = 1200) -> str:
    if not text:
        return ""
    text = re.sub(r"<script[\s\S]*?</script>", " ", text, flags=re.I)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
    text = TAG_RE.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    import html as html_mod

    text = html_mod.unescape(text)
    return text[:limit]


def _match_keywords(item: dict, keywords: list[str]) -> bool:
    if not keywords:
        return True
    haystack = " ".join(
        str(item.get(k, "") or "") for k in ("title", "company", "description", "tags")
    ).lower()
    return any(kw.lower() in haystack for kw in keywords)


def fetch_remoteok(keywords: list[str]) -> list[dict]:
    resp = requests.get(
        SOURCES["remoteok"]["url"],
        headers={"User-Agent": "Mozilla/5.0 (JobRadar)"},
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()
    out = []
    for raw in data[1:]:  # 首条为法律声明
        title = str(raw.get("position", "")).strip()
        company = str(raw.get("company", "")).strip()
        if not title:
            continue
        out.append(
            {
                "source": "remoteok",
                "title": title,
                "company": company,
                "location": str(raw.get("location", "")).strip(),
                "url": str(raw.get("url", "")).strip(),
                "description": _strip_html(str(raw.get("description", ""))),
                "tags": [str(t) for t in (raw.get("tags") or [])][:10],
                "posted_at": str(raw.get("date", "")),
            }
        )
    return [item for item in out if _match_keywords(item, keywords)]


def _parse_rss(xml_text: str, source_key: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    items = root.findall(".//item")
    out = []
    for node in items:
        title = (node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        if not title or not link:
            continue
        if source_key == "weworkremotely" and ":" in title:
            company, _, title = title.partition(":")
            company = company.strip()
            title = title.strip()
        out.append(
            {
                "source": source_key,
                "title": title,
                "company": company if source_key == "weworkremotely" else "",
                "location": "",
                "url": link,
                "description": _strip_html(node.findtext("description") or ""),
                "tags": [],
                "posted_at": (node.findtext("pubDate") or "").strip(),
            }
        )
    return out


def fetch_rss(source_key: str, keywords: list[str]) -> list[dict]:
    resp = requests.get(
        SOURCES[source_key]["url"],
        headers={"User-Agent": "Mozilla/5.0 (JobRadar)"},
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    items = _parse_rss(resp.text, source_key)
    return [item for item in items if _match_keywords(item, keywords)]


class JobRadar:
    """雷达池：设置 + 条目 + 去重抓取。"""

    def __init__(self, path: str | Path = "data/job_radar.json"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data = self._load()

    def _load(self) -> dict:
        if self.path.exists():
            try:
                return json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"settings": dict(DEFAULT_SETTINGS), "items": []}

    def _save(self) -> None:
        self.path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8"
        )

    @property
    def settings(self) -> dict:
        return self.data["settings"]

    def update_settings(self, keywords: list[str] | None = None, sources: dict | None = None) -> dict:
        if keywords is not None:
            self.data["settings"]["keywords"] = [k.strip() for k in keywords if k.strip()]
        if sources is not None:
            self.data["settings"]["sources"].update(
                {k: bool(v) for k, v in sources.items() if k in SOURCES}
            )
        self._save()
        return self.settings

    def refresh(self) -> dict:
        """抓取所有启用源，合并去重。返回 {fetched, added, errors}。"""
        keywords = self.settings.get("keywords", [])
        enabled = [k for k, v in self.settings.get("sources", {}).items() if v]
        existing_urls = {item["url"] for item in self.data["items"]}
        added, errors, fetched = 0, [], 0
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
        for key in enabled:
            try:
                if key == "remoteok":
                    items = fetch_remoteok(keywords)
                else:
                    items = fetch_rss(key, keywords)
                fetched += len(items)
                for item in items:
                    if item["url"] in existing_urls:
                        continue
                    existing_urls.add(item["url"])
                    self.data["items"].append(
                        {
                            "id": f"radar{abs(hash(item['url'])) % 10**10}",
                            "status": "new",
                            "fetched_at": now,
                            **item,
                        }
                    )
                    added += 1
            except Exception as exc:  # 单源失败不影响其他源
                errors.append(f"{SOURCES[key]['label']}: {type(exc).__name__}: {exc}")
        self._save()
        return {"fetched": fetched, "added": added, "errors": errors}

    def list_items(self, status: str = "", keyword: str = "") -> list[dict]:
        items = self.data["items"]
        if status:
            items = [i for i in items if i.get("status") == status]
        if keyword:
            kw = keyword.lower()
            items = [
                i
                for i in items
                if kw in i["title"].lower() or kw in (i.get("company") or "").lower()
            ]
        return list(reversed(items))  # 新抓的在前

    def get_item(self, item_id: str) -> dict | None:
        return next((i for i in self.data["items"] if i["id"] == item_id), None)

    def set_status(self, item_id: str, status: str) -> dict | None:
        item = self.get_item(item_id)
        if not item:
            return None
        item["status"] = status
        self._save()
        return item

    def remove_item(self, item_id: str) -> bool:
        before = len(self.data["items"])
        self.data["items"] = [i for i in self.data["items"] if i["id"] != item_id]
        changed = len(self.data["items"]) < before
        if changed:
            self._save()
        return changed
