"""岗位导入：URL 抓取 + JD 智能解析（对标 Teal/Huntr 的一键导入岗位）。

- URL 抓取：requests 拉取页面，HTMLParser 提取正文文本（无 bs4 依赖）。
- JD 解析：LLM 输出结构化 JSON；离线时降级为启发式提取，保证始终可入库。
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser

import requests

from interview_engine import _extract_json, default_llm

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 CareerRagAgent/1.0"
)
_MAX_TEXT_CHARS = 12000
_TIMEOUT_SECONDS = 15

PARSE_JD_PROMPT = """以下是一段招聘信息原文（可能来自网页抓取或用户粘贴）。
请解析为结构化 JSON：
{{
  "company": "公司名（无法确定则为空字符串）",
  "title": "岗位名称",
  "location": "工作地点（无法确定则为空字符串）",
  "raw_description": "JD 核心原文（清理掉导航、广告、页脚等无关内容，保留岗位职责与任职要求）",
  "required_skills": ["任职要求条目1", "任职要求条目2"],
  "preferred_skills": ["加分项1"]
}}

招聘信息原文：
{text}"""


class _TextExtractor(HTMLParser):
    """提取 HTML 可见文本，跳过 script/style/noscript。"""

    _SKIP_TAGS = {"script", "style", "noscript", "svg", "head"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.chunks: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self._SKIP_TAGS:
            self._skip_depth += 1
        elif tag in {"br", "p", "div", "li", "tr", "h1", "h2", "h3", "h4", "section"}:
            self.chunks.append("\n")

    def handle_endtag(self, tag):
        if tag in self._SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data):
        if not self._skip_depth and data.strip():
            self.chunks.append(data)


def strip_html(html: str) -> str:
    """从 HTML 中提取可见正文文本。"""
    extractor = _TextExtractor()
    try:
        extractor.feed(html)
    except Exception:
        pass
    text = "".join(extractor.chunks)
    # 合并多余空白
    lines = [re.sub(r"[ \t\u3000]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def fetch_url_text(url: str, timeout: int = _TIMEOUT_SECONDS) -> str:
    """抓取网页并提取正文文本。失败抛异常，由路由转为 400。"""
    if not re.match(r"^https?://", url):
        url = "https://" + url
    response = requests.get(
        url,
        headers={"User-Agent": USER_AGENT},
        timeout=timeout,
    )
    response.raise_for_status()
    ctype = response.headers.get("Content-Type", "")
    if "html" in ctype or not ctype:
        return strip_html(response.text)
    return response.text


def _heuristic_parse(text: str) -> dict:
    """无 LLM 时的启发式解析：取首行做标题，标记行做任职要求。"""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    title = ""
    title_keywords = ("工程师", "开发", "实习", "经理", "专员", "算法", "产品", "运营")
    for line in lines[:6]:
        if 4 <= len(line) <= 40 and any(k in line for k in title_keywords):
            title = line[:40]
            break
    if not title and lines:
        title = lines[0][:40]

    required: list[str] = []
    for line in lines:
        if len(line) > 6 and re.search(r"熟悉|掌握|了解|精通|具备", line) and len(line) <= 60:
            required.append(line[:60])
    return {
        "company": "",
        "title": title or "未命名岗位",
        "location": "",
        "raw_description": text[:_MAX_TEXT_CHARS],
        "required_skills": list(dict.fromkeys(required))[:8],
        "preferred_skills": [],
    }


def parse_jd_text(text: str, llm=default_llm) -> dict:
    """把 JD 原文解析为 JobPosting 所需字段。LLM 不可用时启发式降级。"""
    text = text.strip()[:_MAX_TEXT_CHARS]
    if not text:
        raise ValueError("JD 内容为空。")

    data = _extract_json(
        llm(
            "你是招聘信息解析器。请严格输出 JSON，不要输出其他文字。",
            PARSE_JD_PROMPT.format(text=text[:8000]),
        )
    )

    def _str_list(value) -> list[str]:
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return []

    title = str(data.get("title", "")).strip()
    description = str(data.get("raw_description", "")).strip()
    if not title or not description:
        heuristic = _heuristic_parse(text)
        title = title or heuristic["title"]
        description = description or heuristic["raw_description"]
        required = _str_list(data.get("required_skills")) or heuristic["required_skills"]
        preferred = _str_list(data.get("preferred_skills"))
    else:
        required = _str_list(data.get("required_skills"))
        preferred = _str_list(data.get("preferred_skills"))

    return {
        "company": str(data.get("company", "")).strip() or "待补充",
        "title": title[:80],
        "location": str(data.get("location", "")).strip()[:60],
        "raw_description": description[:_MAX_TEXT_CHARS],
        "required_skills": required,
        "preferred_skills": preferred,
    }
