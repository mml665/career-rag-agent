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
{type_hint}
题目难度要求：{difficulty}
请生成 {count} 道面试题目，覆盖基础、项目深挖、场景应用。
输出 JSON：{{"questions": [{{"question": "题目", "category": "technical|behavioral|project|hr|scenario", "difficulty": "easy|medium|hard", "reference_points": ["考察点1", "考察点2"]}}]}}"""

# 面试类型专属指令（对齐 MORT / CoPilot Interview 的多类型面试配置）
INTERVIEW_TYPE_HINTS = {
    "technical": "聚焦技术栈原理、工程实践与系统设计，围绕岗位核心技能出题。",
    "behavioral": "聚焦行为面试（STAR 法则）：团队协作、冲突处理、抗压、失败复盘等经历。",
    "project": "聚焦简历/履历中的项目：技术选型、架构权衡、量化结果、个人贡献。",
    "scenario": "聚焦情景假设题：线上事故处理、需求变更、资源不足等真实工作场景。",
    "hr": "聚焦 HR 面：自我介绍、职业规划、离职原因、薪资沟通、反问环节。",
    "english": "请全程使用英文出题（English interview），模拟外企/海外岗位英文面试，考察表达流畅度与专业性。",
    "mixed": "综合技术、行为、项目、情景题，模拟真实校招/社招全流程。",
}
DIFFICULTY_HINTS = {
    "easy": "全部题目为基础难度（easy）。",
    "medium": "全部题目为中等难度（medium）。",
    "hard": "全部题目为高难度（hard），要求深挖原理与量化细节。",
    "mixed": "难度分布约 30% easy、50% medium、20% hard。",
}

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
  "improvements": ["改进建议1", "改进建议2"],
  "model_answer": "针对该题目的参考示范回答（STAR 结构，3-5句，可直接学习模仿）"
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

LIVE_ASSIST_PROMPT = """你是实时面试提词助手，候选人正在面试中，必须在几秒内给出可用的回答要点。
目标岗位：{role}
面试官问题：{question}
候选人真实履历/项目资料（优先使用，不得编造）：
{context}

要求：
- outline：3-6 条回答要点，按"结论先行 → 论据 → 量化结果"组织，每条一句话
- key_terms：回答中应该出现的关键词或术语（4-8 个）
- opener：一句可以直接开口说的开场白
- warning：1 句注意事项（如避免吹嘘、需要先澄清的点），没有则空字符串
输出 JSON：{{"outline": ["要点"], "key_terms": ["词"], "opener": "开场白", "warning": "注意事项"}}"""

COVER_LETTER_PROMPT = """目标岗位：{company} {title}
JD 要点（截取）：
{jd_digest}

候选人真实履历证据（只允许使用这些内容，不得编造）：
{evidence}

请生成求职材料，输出 JSON：
{{
  "cover_letter": "求职信全文（300-450 字，中文。含称呼与开头点题、2-3 段与 JD 匹配的经历论证、结尾表达意愿）",
  "followup_email": "投递 3 天后可发送的跟进邮件草稿，格式：主题：xxx\\n\\n正文"
}}"""


def default_llm(system: str, user: str) -> str:
    """项目默认 DashScope ChatOpenAI 调用，供其他模块复用。"""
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
        self._llm = llm or default_llm

    def generate_questions(
        self,
        role: str,
        interview_type: str,
        count: int = 5,
        difficulty: str = "mixed",
    ) -> list[dict]:
        """生成面试题。interview_type 决定题目侧重，difficulty 决定难度分布。"""
        data = _extract_json(
            self._llm(
                SYSTEM_PROMPT,
                GENERATE_QUESTIONS_PROMPT.format(
                    role=role or "软件工程师",
                    interview_type=interview_type,
                    type_hint=INTERVIEW_TYPE_HINTS.get(interview_type, ""),
                    difficulty=DIFFICULTY_HINTS.get(difficulty, DIFFICULTY_HINTS["mixed"]),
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

        # 规则降级：按面试类型给通用题库
        generic = [
            ("请做一个简短的自我介绍，突出你与「{role}」岗位相关的经历。", "behavioral", "easy"),
            ("讲一个你最有挑战的项目，你是如何定位并解决问题的？", "project", "medium"),
            ("请解释一个你熟悉的核心技术概念，并说明它在项目中的实际应用。", "technical", "medium"),
            ("如果你加入团队后发现一个线上问题，你会如何排查和处理？", "scenario", "hard"),
            ("你的职业规划是什么？为什么选择我们这个方向？", "hr", "easy"),
        ]
        typed = {
            "technical": [
                ("请介绍你最熟悉的技术栈，并解释其核心原理与适用场景。", "technical", "medium"),
                ("系统设计题：如何设计一个支撑高并发的服务？说说分层与容错。", "technical", "hard"),
                ("讲一次你排查过的最棘手的线上/性能问题，定位过程和根因是什么？", "scenario", "medium"),
                ("你对岗位要求中的关键技术（如数据库/中间件）理解到什么深度？", "technical", "medium"),
                ("你通常如何保证代码质量与工程规范？", "technical", "easy"),
            ],
            "behavioral": [
                ("讲一次你和同事产生分歧的经历，你是如何处理的？", "behavioral", "medium"),
                ("描述一次你在高压/多任务并行下交付的经历。", "behavioral", "medium"),
                ("说一次你失败的经历，你从中学到了什么？", "behavioral", "easy"),
                ("举一个你主动推动团队改进流程或效率的例子。", "behavioral", "hard"),
                ("你如何平衡质量与交付时间？给一个真实案例。", "behavioral", "medium"),
            ],
            "project": [
                ("介绍你简历中最重要的项目：背景、你的角色、最终量化结果。", "project", "medium"),
                ("项目中技术选型时你对比过哪些方案？为什么最终选了这个？", "project", "hard"),
                ("这个项目里你个人（而非团队）最大的贡献是什么？", "project", "medium"),
                ("如果让你重做这个项目，你会改进哪些设计？", "project", "medium"),
                ("项目中最难的技术点是什么？你是如何攻克的？", "project", "hard"),
            ],
            "scenario": [
                ("上线后发现严重 bug，用户在流失，你的前 30 分钟会做什么？", "scenario", "hard"),
                ("需求评审时你发现需求不合理，你会怎么处理？", "scenario", "medium"),
                ("排期只剩一半但需求不变，你怎么办？", "scenario", "medium"),
                ("新入职发现团队代码质量差、无规范，你会怎么做？", "scenario", "medium"),
                ("你负责的模块被兄弟团队投诉接口不稳定，如何解决？", "scenario", "hard"),
            ],
            "hr": [
                ("请用 1 分钟做一个自我介绍。", "hr", "easy"),
                ("你的职业规划是什么？为什么选择我们？", "hr", "easy"),
                ("你为什么离开上一家公司/为什么想换工作？", "hr", "medium"),
                ("你的薪资期望是多少？依据是什么？", "hr", "medium"),
                ("你有什么想问我们的吗？（反问环节考察）", "hr", "easy"),
            ],
            "english": [
                ("Please introduce yourself in English, focusing on your fit for this role.", "behavioral", "easy"),
                ("Walk me through the most challenging project on your resume in English.", "project", "medium"),
                ("Describe a time you disagreed with a teammate. How did you resolve it?", "behavioral", "medium"),
                ("How do you prioritize when everything is urgent? Answer in English.", "scenario", "medium"),
                ("What are your salary expectations and career goals? (in English)", "hr", "easy"),
            ],
        }
        templates = typed.get(interview_type, generic) or generic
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
        model_answer = str(data.get("model_answer", "")).strip()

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

        if not model_answer:
            # 离线降级：给出 STAR 答题框架提示（对齐 CoPilot Interview 的 model answer）
            model_answer = (
                "参考框架（STAR）：先一句概括结论；再说清背景（Situation）"
                "与你承担的任务（Task）；重点讲你的具体行动（Action）——"
                "技术选型、方案取舍、个人贡献；最后用量化数据收尾（Result），"
                "例如“X 时间内将 Y 指标提升 Z%”，并做一句复盘收束。"
            )

        return {
            "scores": dimensions,
            "feedback": feedback,
            "highlights": highlights,
            "improvements": improvements,
            "model_answer": model_answer,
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

    def live_assist(self, role: str, question: str, context: str = "") -> dict:
        """实时提词：给出可直接口述的回答要点（对标 CoPilot Interview Live Mode）。"""
        data = _extract_json(
            self._llm(
                "你是实时面试提词助手。请严格输出 JSON，不要输出其他文字。",
                LIVE_ASSIST_PROMPT.format(
                    role=role or "软件工程师",
                    question=question,
                    context=context or "（无资料，请给出通用高分答题框架）",
                ),
            )
        )
        outline = _string_list(data.get("outline"))
        opener = str(data.get("opener", "")).strip()
        if not outline:
            # 规则降级：STAR 要点 + 资料行提示
            outline = [
                "先用一句话给出结论或总括观点",
                "说清背景与你承担的任务（Situation / Task）",
                "重点讲具体行动：技术选型、方案取舍、个人贡献（Action）",
                "用量化数据收尾（Result），如“X 时间内将 Y 提升 Z%”",
            ]
            if context:
                material_lines = [
                    line.strip("- ").strip()
                    for line in context.splitlines()
                    if line.strip().startswith("-")
                ]
                for line in material_lines[:3]:
                    outline.insert(1, f"结合素材：{line[:60]}")
        return {
            "outline": outline,
            "key_terms": _string_list(data.get("key_terms")),
            "opener": opener or "这个问题我从两个层面来说：先说结论，再说依据。",
            "warning": str(data.get("warning", "")).strip(),
        }

    def cover_letter(
        self, company: str, title: str, jd_digest: str, evidence: str
    ) -> dict:
        """生成求职信与跟进邮件草稿（对标 Huntr 的求职材料生成）。"""
        data = _extract_json(
            self._llm(
                "你是求职辅导专家。请严格输出 JSON，不要输出其他文字。",
                COVER_LETTER_PROMPT.format(
                    company=company or "贵公司",
                    title=title or "目标岗位",
                    jd_digest=jd_digest or "（未提供 JD，请基于岗位名称与履历证据撰写）",
                    evidence=evidence or "（无履历证据，请给出可填空模板）",
                ),
            )
        )
        letter = str(data.get("cover_letter", "")).strip()
        email = str(data.get("followup_email", "")).strip()
        if not letter:
            # 规则降级：可填空模板
            match_lines = [
                line.strip("- ").strip()
                for line in evidence.splitlines()
                if line.strip().startswith("-")
            ]
            match_block = "\n".join(
                f"- {line[:80]}" for line in match_lines[:3]
            ) or "- （此处填写与 JD 匹配的项目经历与量化结果）"
            letter = (
                f"尊敬的招聘负责人：\n\n"
                f"您好！我应聘{company or '贵公司'}的{title or '该岗位'}。"
                f"我关注贵团队在相关方向的业务积累，与我的经历高度契合：\n"
                f"{match_block}\n\n"
                "以上经历让我具备快速上手该岗位所需的核心能力。期待有机会进一步沟通，"
                "随信附上我的简历，感谢您的时间。\n\n此致\n敬礼"
            )
        if not email:
            email = (
                f"主题：应聘{title or '贵司岗位'}——跟进沟通\n\n"
                "您好，我是日前投递该岗位的候选人。想再次表达对这个机会的兴趣，"
                "如需补充材料或安排沟通，我随时方便。期待您的回复！"
            )
        return {"cover_letter": letter, "followup_email": email}
