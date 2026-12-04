"""AI 面试引擎：出题、追问、逐轮评分与综合报告。

设计要点：
- 复用 rag_agent 的 DashScope 配置（同一个 ChatOpenAI 入口）。
- LLM 不可用时自动降级为规则生成，保证功能始终可用（离线可跑）。
- 所有模型返回经过严格 JSON 解析与字段校验，避免脏数据入库。
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Callable


SYSTEM_PROMPT = """你是一位资深技术面试官，正在对候选人进行中文模拟面试。
请严格输出 JSON，不要输出其他文字。评分为 0-10 的数字。"""

GENERATE_QUESTIONS_PROMPT = """目标岗位：{role}
面试类型：{interview_type}
请生成 {count} 道面试题目，覆盖基础、项目深挖、场景应用。
输出 JSON：{{"questions": [{{"question": "题目", "category": "technical|behavioral|project|hr|scenario", "difficulty": "easy|medium|hard", "reference_points": ["考察点1", "考察点2"]}}]}}"""

FOLLOWUP_PROMPT = """岗位：{role}
题目：{question}
候选人回答：{answer}
{evidence_block}
请提出 1 个有深度的追问，针对回答中含糊或值得深挖的部分。
如果提供了候选人履历证据，必须围绕证据中的具体项目/技能深挖细节（如技术方案选择、数据结果、个人贡献），不要泛泛而问。
输出 JSON：{{"followup": "追问内容"}}"""

DEEP_DIVE_PROMPT = """你是技术面试官，正在深挖候选人的项目经历。
候选人回答：{answer}
已知履历证据：{evidence}
请提出一个具体的技术追问，要求候选人解释实现细节、权衡取舍或量化结果。
输出 JSON：{{"followup": "追问内容"}}"""

EVALUATE_PROMPT = """岗位：{role}
题目：{question}
候选人回答：{answer}
请评估这次回答，输出 JSON：
{{
  "scores": {{"content": 内容质量0-10, "logic": 逻辑表达0-10, "evidence": 证据支撑0-10, "relevance": 岗位相关性0-10}},
  "feedback": "总体反馈，2-3句",
  "highlights": ["亮点1", "亮点2"],
  "improvements": ["改进建议1", "改进建议2"]
}}"""

REPORT_PROMPT = """岗位：{role}
面试轮次记录：{turns}
请生成综合面试报告，输出 JSON：
{{
  "total_score": 综合分0-10,
  "dimension_scores": {{"content": 0-10, "logic": 0-10, "evidence": 0-10, "relevance": 0-10}},
  "summary": "总体评价，3-5句",
  "strengths": ["优势1", "优势2"],
  "weaknesses": ["短板1", "短板2"],
  "suggestions": ["后续建议1", "后续建议2"],
  "hire_recommendation": "strong_hire|hire|lean_hire|no_hire"
}}"""


def _extract_json(text: str) -> dict:
    """从模型输出中提取首个 JSON 对象。"""
    if not text:
        return {}
    text = text.strip()
    # 去掉 markdown 代码块
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    if start < 0:
        return {}
    depth, in_str, escape = 0, False, False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start : i + 1])
                except json.JSONDecodeError:
                    return {}
    return {}


def _score(value: Any, default: float = 6.0) -> float:
    try:
        num = float(value)
        return round(max(0.0, min(10.0, num)), 1)
    except (TypeError, ValueError):
        return default


def _string_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


class InterviewEngine:
    """面试 AI 引擎。llm 可注入以进行离线测试。"""

    def __init__(self, llm: Callable[[str, str], str] | None = None):
        self._llm = llm or self._default_llm

    def _default_llm(self, system: str, user: str) -> str:
        """调用项目现有的 DashScope ChatOpenAI 入口。"""
        try:
            from langchain_openai import ChatOpenAI

            model = ChatOpenAI(
                api_key=os.getenv("DASHSCOPE_API_KEY") or os.getenv("OPENAI_API_KEY", ""),
                base_url=os.getenv("DASHSCOPE_BASE_URL")
                or "https://dashscope.aliyuncs.com/compatible-mode/v1",
                model=os.getenv("OPENAI_MODEL", "glm-5.2"),
                temperature=0.3,
            )
            from langchain_core.messages import HumanMessage, SystemMessage

            response = model.invoke(
                [SystemMessage(content=system), HumanMessage(content=user)]
            )
            return str(response.content)
        except Exception:
            # 离线或模型不可用时返回空串，走规则降级
            return ""

    def generate_questions(
        self, role: str, interview_type: str, count: int = 5
    ) -> list[dict]:
        """生成面试题。"""
        data = _extract_json(
            self._llm(
                SYSTEM_PROMPT,
                GENERATE_QUESTIONS_PROMPT.format(
                    role=role or "软件工程师",
                    interview_type=interview_type,
                    count=count,
                ),
            )
        )
        questions = data.get("questions", [])
        result = []
        for item in questions if isinstance(questions, list) else []:
            if not isinstance(item, dict):
                continue
            question = str(item.get("question", "")).strip()
            if not question:
                continue
            result.append(
                {
                    "question": question,
                    "category": item.get("category", "technical"),
                    "difficulty": item.get("difficulty", "medium"),
                    "reference_points": _string_list(item.get("reference_points")),
                }
            )
        if result:
            return result[:count]

        # 规则降级：基于岗位生成通用题库
        templates = [
            ("请做一个简短的自我介绍，突出你与「{role}」岗位相关的经历。", "behavioral", "easy"),
            ("讲一个你最有挑战的项目，你是如何定位并解决问题的？", "project", "medium"),
            ("请解释一个你熟悉的核心技术概念，并说明它在项目中的实际应用。", "technical", "medium"),
            ("如果你加入团队后发现一个线上问题，你会如何排查和处理？", "scenario", "hard"),
            ("你的职业规划是什么？为什么选择我们这个方向？", "hr", "easy"),
        ]
        return [
            {
                "question": q.format(role=role or "目标岗位"),
                "category": cat,
                "difficulty": diff,
                "reference_points": [],
            }
            for q, cat, diff in templates[:count]
        ]

    def generate_followup(
        self,
        role: str,
        question: str,
        answer: str,
        evidence_context: str = "",
    ) -> str:
        """针对回答生成追问。传入 evidence_context 时围绕履历证据深挖。"""
        evidence_block = (
            f"候选人履历证据（必须围绕这些内容深挖）：\n{evidence_context}"
            if evidence_context
            else ""
        )
        data = _extract_json(
            self._llm(
                SYSTEM_PROMPT,
                FOLLOWUP_PROMPT.format(
                    role=role or "目标岗位",
                    question=question,
                    answer=answer,
                    evidence_block=evidence_block,
                ),
            )
        )
        followup = str(data.get("followup", "")).strip()
        if followup:
            return followup
        if evidence_context:
            # 规则降级：从证据里挑一条，构造深挖问题
            first_line = next(
                (line.strip() for line in evidence_context.splitlines() if line.strip()),
                "",
            )
            if first_line:
                return (
                    f"你提到了「{first_line[:40]}」，请具体说说你在其中的角色、"
                    "技术选型依据，以及可量化的结果？"
                )
        return "你刚才提到的方法有哪些具体的数据或结果可以支撑？能否展开讲讲？"

    def evaluate(self, role: str, question: str, answer: str) -> dict:
        """评估单轮回答。"""
        data = _extract_json(
            self._llm(
                SYSTEM_PROMPT,
                EVALUATE_PROMPT.format(
                    role=role or "目标岗位", question=question, answer=answer
                ),
            )
        )
        scores = data.get("scores") if isinstance(data.get("scores"), dict) else {}
        dimensions = {
            "content": _score(scores.get("content")),
            "logic": _score(scores.get("logic")),
            "evidence": _score(scores.get("evidence")),
            "relevance": _score(scores.get("relevance")),
        }
        highlights = _string_list(data.get("highlights"))
        improvements = _string_list(data.get("improvements"))
        feedback = str(data.get("feedback", "")).strip()

        # 规则降级：基于回答长度与结构化程度
        length = len(answer.strip())
        if length < 30:
            dimensions = {
                "content": 4.0,
                "logic": 4.5,
                "evidence": 3.0,
                "relevance": 5.0,
            }
            feedback = feedback or "回答偏简短，建议用 STAR 法则补充背景、行动与结果。"
            improvements = improvements or ["补充具体数据和结果", "按背景-任务-行动-结果组织回答"]
        else:
            dimensions = {
                "content": 7.0,
                "logic": 7.0,
                "evidence": 6.5,
                "relevance": 7.5,
            }
            feedback = feedback or "回答完整，建议进一步量化成果以增强说服力。"
            highlights = highlights or ["回答结构较完整"]

        return {
            "scores": dimensions,
            "feedback": feedback,
            "highlights": highlights,
            "improvements": improvements,
        }

    def build_report(self, role: str, turns: list[dict]) -> dict:
        """根据所有轮次生成综合报告。"""
        data = _extract_json(
            self._llm(
                SYSTEM_PROMPT,
                REPORT_PROMPT.format(
                    role=role or "目标岗位",
                    turns=json.dumps(turns, ensure_ascii=False)[:6000],
                ),
            )
        )
        dimension_scores = data.get("dimension_scores") or {}
        if not isinstance(dimension_scores, dict):
            dimension_scores = {}

        # 若模型未给出维度分，按轮次均值计算
        keys = ["content", "logic", "evidence", "relevance"]
        if not dimension_scores:
            for key in keys:
                values = [
                    _score(turn.get("scores", {}).get(key))
                    for turn in turns
                    if turn.get("scores")
                ]
                dimension_scores[key] = (
                    round(sum(values) / len(values), 1) if values else 6.0
                )
        else:
            dimension_scores = {
                key: _score(dimension_scores.get(key)) for key in keys
            }

        total = data.get("total_score")
        if total is None:
            total = round(sum(dimension_scores.values()) / len(dimension_scores), 1)
        else:
            total = _score(total)

        return {
            "total_score": total,
            "dimension_scores": dimension_scores,
            "summary": str(data.get("summary", "")).strip()
            or f"本次共完成 {len(turns)} 轮面试，整体表现稳定，建议继续强化项目成果的量化表达。",
            "strengths": _string_list(data.get("strengths")),
            "weaknesses": _string_list(data.get("weaknesses")),
            "suggestions": _string_list(data.get("suggestions")),
            "hire_recommendation": str(data.get("hire_recommendation", "lean_hire")),
        }
