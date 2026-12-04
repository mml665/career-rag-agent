import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from api.deps import get_career_store
from api.main import app
from career_store import CareerStore
from interview_engine import InterviewEngine, _extract_json


class InterviewEngineTests(unittest.TestCase):
    def test_extract_json_plain(self):
        self.assertEqual(_extract_json('{"a": 1}'), {"a": 1})

    def test_extract_json_code_block(self):
        data = _extract_json('```json\n{"questions": []}\n```')
        self.assertEqual(data, {"questions": []})

    def test_extract_json_embedded(self):
        self.assertEqual(_extract_json('结果：{"score": 8} 完毕'), {"score": 8})

    def test_extract_json_invalid(self):
        self.assertEqual(_extract_json("not json"), {})

    def test_generate_questions_fallback(self):
        engine = InterviewEngine(llm=lambda system, user: "")
        questions = engine.generate_questions("AI工程师", "mixed", 3)
        self.assertEqual(len(questions), 3)
        self.assertTrue(all(item["question"] for item in questions))
        self.assertTrue(all(item["category"] for item in questions))

    def test_generate_questions_type_specific_fallback(self):
        engine = InterviewEngine(llm=lambda system, user: "")
        for interview_type in ("technical", "behavioral", "scenario", "hr", "english"):
            questions = engine.generate_questions("AI工程师", interview_type, 2)
            self.assertEqual(len(questions), 2, interview_type)
            self.assertTrue(all(item["question"] for item in questions))

    def test_generate_questions_passes_type_and_difficulty_hints(self):
        captured = {}

        def fake_llm(system, user):
            captured["user"] = user
            return ""

        engine = InterviewEngine(llm=fake_llm)
        engine.generate_questions("AI工程师", "english", 2, difficulty="hard")
        self.assertIn("英文出题", captured["user"])
        self.assertIn("高难度", captured["user"])

    def test_evaluate_fallback_includes_model_answer(self):
        engine = InterviewEngine(llm=lambda system, user: "")
        result = engine.evaluate("AI工程师", "题目", "我做了RAG项目并拿到了量化结果")
        self.assertTrue(result["model_answer"].strip())

    def test_evaluate_from_llm_includes_model_answer(self):
        def fake_llm(system, user):
            return (
                '{"scores": {"content": 8, "logic": 8, "evidence": 7, "relevance": 8}, '
                '"feedback": "不错", "highlights": ["结构清晰"], '
                '"improvements": ["补充数据"], "model_answer": "参考示范回答"}'
            )

        engine = InterviewEngine(llm=fake_llm)
        result = engine.evaluate("AI工程师", "题目", "回答")
        self.assertEqual(result["model_answer"], "参考示范回答")

    def test_generate_questions_from_llm(self):
        def fake_llm(system, user):
            return (
                '{"questions": [{"question": "自定义题", "category": "technical", '
                '"difficulty": "hard", "reference_points": ["Python"]}]}'
            )

        engine = InterviewEngine(llm=fake_llm)
        questions = engine.generate_questions("AI工程师", "technical", 3)
        self.assertEqual(len(questions), 1)
        self.assertEqual(questions[0]["question"], "自定义题")
        self.assertEqual(questions[0]["reference_points"], ["Python"])

    def test_followup_fallback(self):
        engine = InterviewEngine(llm=lambda system, user: "")
        followup = engine.generate_followup("AI工程师", "题目", "回答")
        self.assertTrue(followup.strip())
        self.assertIn("？", followup)

    def test_evaluate_fallback_short_answer(self):
        engine = InterviewEngine(llm=lambda system, user: "")
        result = engine.evaluate("AI工程师", "题目", "短")
        self.assertEqual(
            set(result["scores"]), {"content", "logic", "evidence", "relevance"}
        )
        self.assertLess(result["scores"]["content"], 6)
        self.assertTrue(result["improvements"])

    def test_build_report_from_turns(self):
        engine = InterviewEngine(llm=lambda system, user: "")
        turns = [
            {
                "scores": {
                    "content": 8,
                    "logic": 7,
                    "evidence": 6,
                    "relevance": 9,
                }
            }
        ]
        report = engine.build_report("AI工程师", turns)
        self.assertEqual(report["total_score"], 7.5)
        self.assertEqual(report["dimension_scores"]["content"], 8)


class InterviewStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.gettempdir()) / "career_interview_unit_test.db"
        if self.tmp.exists():
            self.tmp.unlink()
        self.store = CareerStore(db_path=self.tmp)

    def tearDown(self):
        if self.tmp.exists():
            self.tmp.unlink()

    def test_question_crud(self):
        q = self.store.add_interview_question(
            "讲讲你的项目", category="project", tags=["Python", "RAG"]
        )
        self.assertEqual(q.category, "project")
        self.assertEqual(len(self.store.list_interview_questions()), 1)
        self.assertTrue(self.store.delete_interview_question(q.question_id))
        self.assertEqual(len(self.store.list_interview_questions()), 0)

    def test_question_validation(self):
        with self.assertRaises(ValueError):
            self.store.add_interview_question("题目", category="unknown")

    def test_answer_crud(self):
        q = self.store.add_interview_question("题目")
        a = self.store.add_interview_answer(q.question_id, "我的回答", self_rating=4)
        self.assertEqual(a.self_rating, 4)
        updated = self.store.update_interview_answer(a.answer_id, review_notes="复盘")
        self.assertEqual(updated.review_notes, "复盘")
        self.assertTrue(self.store.delete_interview_answer(a.answer_id))

    def test_mock_interview_flow(self):
        interview = self.store.add_mock_interview(
            target_role="AI工程师", interview_type="mixed"
        )
        turn = self.store.add_mock_interview_turn(
            interview.interview_id, 0, "自我介绍", "回答", scores={"content": 8}
        )
        self.assertEqual(turn.scores["content"], 8)
        done = self.store.update_mock_interview(
            interview.interview_id,
            status="completed",
            total_score=8.0,
            report={"summary": "表现良好"},
        )
        self.assertEqual(done.status, "completed")
        self.assertEqual(len(self.store.list_mock_interview_turns(interview.interview_id)), 1)

    def test_new_mock_interview_types(self):
        for interview_type in ("scenario", "hr", "english"):
            session = self.store.add_mock_interview(
                target_role="AI工程师", interview_type=interview_type
            )
            self.assertEqual(session.interview_type, interview_type)
        with self.assertRaises(ValueError):
            self.store.add_mock_interview(target_role="AI工程师", interview_type="unknown")

    def test_application_event(self):
        from db import Database

        with self.store._db._connect() as conn:
            conn.execute(
                "INSERT INTO job_postings (job_id, company, title, raw_description, created_at) "
                "VALUES ('j1', '公司', '岗位', 'JD', '')"
            )
            conn.execute(
                "INSERT INTO applications (application_id, job_id, status, created_at, updated_at) "
                "VALUES ('app1', 'j1', 'applied', '', '')"
            )
        event = self.store.add_application_event(
            "app1", event_type="interview", payload={"round": 1}, note="一面"
        )
        self.assertEqual(event.payload["round"], 1)
        self.assertEqual(len(self.store.list_application_events("app1")), 1)


class InterviewApiTestBase(unittest.TestCase):
    """API 测试夹具：临时库 + 离线引擎 + 依赖覆盖。"""

    def setUp(self):
        self.tmp = Path(tempfile.gettempdir()) / "career_interview_api_test.db"
        if self.tmp.exists():
            self.tmp.unlink()
        self.store = CareerStore(db_path=self.tmp)

        import api.routes.interviews as interviews_module

        self.original_engine = interviews_module._engine
        interviews_module._engine = InterviewEngine(llm=lambda system, user: "")

        app.dependency_overrides[get_career_store] = lambda: self.store
        self.client = TestClient(app)

    def tearDown(self):
        import api.routes.interviews as interviews_module

        interviews_module._engine = self.original_engine
        app.dependency_overrides.clear()
        if self.tmp.exists():
            self.tmp.unlink()

class InterviewApiTests(InterviewApiTestBase):
    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_question_and_answer_api(self):
        response = self.client.post(
            "/api/interview/questions",
            json={"question": "讲讲你的项目", "category": "project"},
        )
        self.assertEqual(response.status_code, 200)
        qid = response.json()["question_id"]

        response = self.client.post(
            "/api/interview/answers",
            json={"question_id": qid, "answer": "我的回答", "self_rating": 4},
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.get("/api/interview/answers", params={"question_id": qid})
        self.assertEqual(len(response.json()), 1)

    def test_evaluate_api(self):
        response = self.client.post(
            "/api/interview/evaluate",
            json={"question": "题目", "answer": "回答"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("scores", response.json())

    def test_mock_interview_full_flow(self):
        q = self.client.post(
            "/api/interview/questions", json={"question": "题目"}
        ).json()

        session = self.client.post(
            "/api/interview/mock",
            json={
                "target_role": "AI工程师",
                "interview_type": "mixed",
                "question_ids": [q["question_id"]],
                "count": 1,
            },
        )
        self.assertEqual(session.status_code, 200)
        iid = session.json()["interview_id"]

        response = self.client.post(
            f"/api/interview/mock/{iid}/answer",
            json={"question": "题目", "answer": "我做了RAG项目，用Chroma和BM25混合检索"},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["is_last"])
        self.assertIsNotNone(data["report"])
        self.assertIn("turn_id", data["turn"])
        self.assertTrue(data["evaluation"]["model_answer"])

        status = self.client.get(f"/api/interview/mock/{iid}").json()
        self.assertEqual(status["status"], "completed")

        # 成长趋势：完成一次后应有 1 个会话记录
        stats = self.client.get("/api/interview/stats").json()
        self.assertEqual(stats["sessions"], 1)
        self.assertIsNotNone(stats["latest_total_score"])
        self.assertTrue(stats["weakest_hint"])

    def test_followups_auto_seed_api(self):
        job = self.client.post(
            "/api/jobs",
            json={
                "company": "测试公司",
                "title": "AI工程师",
                "location": "上海",
                "raw_description": "负责大模型应用开发",
                "required_skills": ["Python", "RAG"],
            },
        ).json()
        self.assertEqual(job["company"], "测试公司")

        app_record = self.client.post(
            "/api/applications",
            json={"job_id": job["job_id"], "status": "submitted", "submitted_at": "2026-12-01"},
        )
        self.assertEqual(app_record.status_code, 200)

        followups = self.client.get("/api/applications/follow-ups").json()
        self.assertEqual(len(followups), 3)
        due_dates = [item["due_date"] for item in followups]
        self.assertEqual(due_dates, sorted(due_dates))
        self.assertTrue(all(item["action"] for item in followups))

    def test_ats_report_api(self):
        job = self.client.post(
            "/api/jobs",
            json={
                "company": "测试公司",
                "title": "AI工程师",
                "location": "上海",
                "raw_description": "负责大模型应用开发，熟悉 Python 与 RAG，熟悉向量数据库",
                "required_skills": ["Python", "RAG"],
                "preferred_skills": ["向量数据库"],
            },
        ).json()

        report = self.client.get(f"/api/jobs/{job['job_id']}/ats-report")
        self.assertEqual(report.status_code, 200)
        data = report.json()
        self.assertIn("coverage_score", data)
        self.assertGreaterEqual(data["total_keywords"], 3)
        self.assertIn("Python", data["matched_keywords"] + data["missing_keywords"])
        # required_skills 必须出现在关键词里
        for skill in ("Python", "RAG"):
            self.assertIn(skill, [d["keyword"] for d in data["details"]])

        missing = self.client.get("/api/jobs/not-exist/ats-report")
        self.assertEqual(missing.status_code, 404)

# ---- P1 对齐：岗位导入 / 实时提词 / 求职信 ----


class JobImportTests(InterviewApiTestBase):
    def test_strip_html(self):
        from job_import import strip_html

        html = "<html><head><style>p{color:red}</style></head><body><h1>AI工程师</h1><p>熟悉 Python 与 RAG</p><script>var x=1;</script></body></html>"
        text = strip_html(html)
        self.assertIn("AI工程师", text)
        self.assertIn("熟悉 Python 与 RAG", text)
        self.assertNotIn("var x", text)
        self.assertNotIn("color:red", text)

    def test_heuristic_parse(self):
        from job_import import _heuristic_parse

        jd = "某科技公司招聘\nAI算法工程师\n岗位职责：负责大模型应用\n任职要求：\n熟悉 Python，掌握 RAG 架构\n了解向量数据库"
        parsed = _heuristic_parse(jd)
        self.assertIn("工程师", parsed["title"])
        self.assertTrue(parsed["required_skills"])
        self.assertEqual(parsed["raw_description"], jd)

    def test_parse_jd_text_fallback_with_empty_llm(self):
        from job_import import parse_jd_text

        parsed = parse_jd_text(
            "高级后端开发工程师\n职责：负责服务端开发\n要求：熟悉 Go 语言与 MySQL",
            llm=lambda system, user: "",
        )
        self.assertTrue(parsed["title"])
        self.assertTrue(parsed["raw_description"])
        self.assertTrue(parsed["company"])

    def test_parse_jd_text_with_llm(self):
        from job_import import parse_jd_text

        llm_output = '{"company": "示例科技", "title": "RAG工程师", "location": "北京", "raw_description": "负责RAG系统", "required_skills": ["Python"], "preferred_skills": ["LangChain"]}'
        parsed = parse_jd_text("任意原文", llm=lambda system, user: llm_output)
        self.assertEqual(parsed["company"], "示例科技")
        self.assertEqual(parsed["required_skills"], ["Python"])

    def test_import_job_api(self):
        response = self.client.post(
            "/api/jobs/import",
            json={"text": "AI产品工程师招聘\n职责：负责智能体产品研发\n要求：熟悉 Python、RAG 与向量检索"},
        )
        self.assertEqual(response.status_code, 200)
        job = response.json()
        self.assertTrue(job["job_id"])
        self.assertTrue(job["title"])
        self.assertIn("工程师", job["title"])
        self.assertTrue(job["company"])

    def test_import_job_api_requires_input(self):
        response = self.client.post("/api/jobs/import", json={})
        self.assertEqual(response.status_code, 400)


class LiveAssistTests(InterviewApiTestBase):
    def test_live_assist_fallback(self):
        engine = InterviewEngine(llm=lambda system, user: "")
        result = engine.live_assist("AI工程师", "介绍一下你的项目经验", "- [项目] RAG 检索系统，召回率提升 30%")
        self.assertGreaterEqual(len(result["outline"]), 3)
        self.assertTrue(result["opener"])

    def test_live_assist_with_llm(self):
        def fake_llm(system, user):
            self.assertIn("提词", system)
            self.assertIn("介绍一下你自己", user)
            return '{"outline": ["结论：我适合这个岗位", "论据：三年后端经验"], "key_terms": ["微服务"], "opener": "好的。", "warning": "控制时长"}'

        engine = InterviewEngine(llm=fake_llm)
        result = engine.live_assist("后端工程师", "介绍一下你自己")
        self.assertEqual(result["outline"][0], "结论：我适合这个岗位")
        self.assertEqual(result["key_terms"], ["微服务"])
        self.assertEqual(result["warning"], "控制时长")

    def test_live_assist_api(self):
        import api.deps as deps_module

        class _StubRag:
            def search(self, question, top_k=4):
                return []

        original = deps_module.get_rag_assistant
        deps_module.get_rag_assistant = lambda: _StubRag()
        try:
            response = self.client.post(
                "/api/interview/live-assist",
                json={"question": "讲一个你解决过的复杂 bug", "role": "后端工程师"},
            )
        finally:
            deps_module.get_rag_assistant = original
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["question"], "讲一个你解决过的复杂 bug")
        self.assertGreaterEqual(len(data["outline"]), 3)

    def test_live_assist_api_requires_question(self):
        response = self.client.post("/api/interview/live-assist", json={})
        self.assertEqual(response.status_code, 400)


class CoverLetterTests(InterviewApiTestBase):
    def test_cover_letter_fallback(self):
        engine = InterviewEngine(llm=lambda system, user: "")
        result = engine.cover_letter("示例科技", "AI工程师", "负责大模型应用", "- [项目] RAG 系统，召回率 +30%")
        self.assertIn("AI工程师", result["cover_letter"])
        self.assertIn("RAG", result["cover_letter"])
        self.assertIn("主题", result["followup_email"])

    def test_cover_letter_with_llm(self):
        def fake_llm(system, user):
            return '{"cover_letter": "尊敬的招聘负责人：您好。", "followup_email": "主题：跟进\\n正文"}'

        engine = InterviewEngine(llm=fake_llm)
        result = engine.cover_letter("A公司", "后端", "", "")
        self.assertTrue(result["cover_letter"].startswith("尊敬"))
        self.assertIn("跟进", result["followup_email"])

    def test_cover_letter_api(self):
        job = self.client.post(
            "/api/jobs",
            json={"company": "示例科技", "title": "AI工程师", "raw_description": "负责大模型应用开发"},
        ).json()
        app = self.client.post(
            "/api/applications", json={"job_id": job["job_id"], "status": "planned"}
        ).json()

        response = self.client.post(f"/api/applications/{app['application_id']}/cover-letter")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["cover_letter"])
        self.assertIn("主题", data["followup_email"])

        events = self.client.get(f"/api/applications/{app['application_id']}/events").json()
        self.assertTrue(any(e["event_type"] == "cover_letter" for e in events))

    def test_cover_letter_api_404(self):
        response = self.client.post("/api/applications/not-exist/cover-letter")
        self.assertEqual(response.status_code, 404)


# ---- 双空间：面试官空间 / 岗位雷达 / 投递包 ----


class InterviewerSpaceTests(InterviewApiTestBase):
    def setUp(self):
        super().setUp()
        self.token = self.client.post(
            "/api/interviewer/auth", json={"passcode": "interviewer2026"}
        ).json()["token"]
        self.headers = {"X-Interviewer-Token": self.token}

    def test_auth_wrong_passcode(self):
        response = self.client.post(
            "/api/interviewer/auth", json={"passcode": "wrong"}
        )
        self.assertEqual(response.status_code, 401)

    def test_endpoints_require_token(self):
        response = self.client.get("/api/interviewer/overview")
        self.assertEqual(response.status_code, 401)

    def test_session_flow_with_scoring(self):
        # 创建面试官会话（题库为空 → AI 生成降级题目）
        session = self.client.post(
            "/api/interviewer/sessions",
            json={
                "candidate_name": "张三",
                "target_role": "AI工程师",
                "interview_type": "technical",
                "count": 3,
            },
            headers=self.headers,
        )
        self.assertEqual(session.status_code, 200)
        data = session.json()
        self.assertEqual(data["mode"], "interviewer")
        self.assertEqual(data["candidate_name"], "张三")
        self.assertEqual(len(data["question_ids"]), 3)
        iid = data["interview_id"]

        # 记录一轮问答 + 人工评分
        turn = self.client.post(
            f"/api/interviewer/sessions/{iid}/turns",
            json={
                "question": "介绍一下 RAG 的召回流程",
                "answer": "先混合检索再重排",
                "interviewer_score": 8,
                "note": "条理清晰",
            },
            headers=self.headers,
        )
        self.assertEqual(turn.status_code, 200)
        self.assertEqual(turn.json()["scores"]["interviewer"], 8)

        # 打分接口回写会话总分
        scored = self.client.post(
            f"/api/interviewer/sessions/{iid}/turns/{turn.json()['turn_id']}/score",
            json={"score": 9, "note": "补充了细节"},
            headers=self.headers,
        )
        self.assertEqual(scored.status_code, 200)
        self.assertEqual(scored.json()["session_total"], 9.0)

        # 结束会话 → 生成报告
        done = self.client.post(
            f"/api/interviewer/sessions/{iid}/complete", headers=self.headers
        )
        self.assertEqual(done.status_code, 200)
        report = done.json()
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["report"]["interviewer_avg"], 9.0)
        self.assertTrue(report["summary"])

        # 概览中出现在官方面试列表
        overview = self.client.get(
            "/api/interviewer/overview", headers=self.headers
        ).json()
        self.assertTrue(
            any(s["interview_id"] == iid for s in overview["official_sessions"])
        )

    def test_question_bank_management(self):
        created = self.client.post(
            "/api/interviewer/questions",
            json={"question": "讲讲你对向量数据库的理解", "category": "technical"},
            headers=self.headers,
        )
        self.assertEqual(created.status_code, 200)
        qid = created.json()["question_id"]

        listed = self.client.get(
            "/api/interviewer/questions", headers=self.headers
        ).json()
        self.assertTrue(any(q["question_id"] == qid for q in listed))

        deleted = self.client.delete(
            f"/api/interviewer/questions/{qid}", headers=self.headers
        )
        self.assertEqual(deleted.status_code, 200)


class JobRadarTests(unittest.TestCase):
    def _radar(self, tmpdir):
        from job_radar import JobRadar

        return JobRadar(Path(tmpdir) / "radar.json")

    def test_settings_roundtrip(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            radar = self._radar(tmpdir)
            settings = radar.update_settings(
                keywords=["python"], sources={"remoteok": False}
            )
            self.assertEqual(settings["keywords"], ["python"])
            self.assertFalse(settings["sources"]["remoteok"])

    def test_parse_rss(self):
        from job_radar import _parse_rss

        xml = (
            "<rss><channel><item>"
            "<title>Acme Corp: Senior Python Engineer</title>"
            "<link>https://example.com/1</link>"
            "<description>&lt;p&gt;Build things&lt;/p&gt;</description>"
            "<pubDate>Tue, 01 Dec 2026</pubDate>"
            "</item></channel></rss>"
        )
        items = _parse_rss(xml, "weworkremotely")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["company"], "Acme Corp")
        self.assertEqual(items[0]["title"], "Senior Python Engineer")
        self.assertIn("Build things", items[0]["description"])
        self.assertNotIn("<", items[0]["description"])

    def test_keyword_filter(self):
        from job_radar import _match_keywords

        self.assertTrue(
            _match_keywords({"title": "Python Dev", "description": ""}, ["python"])
        )
        self.assertFalse(
            _match_keywords({"title": "Designer", "description": "Figma"}, ["rust"])
        )


class ApplicationPackageTests(InterviewApiTestBase):
    def test_package_endpoint(self):
        job = self.client.post(
            "/api/jobs",
            json={
                "company": "示例科技",
                "title": "AI工程师",
                "raw_description": "负责大模型应用开发",
                "source_url": "https://example.com/job",
            },
        ).json()
        app = self.client.post(
            "/api/applications",
            json={"job_id": job["job_id"], "status": "planned"},
        ).json()

        response = self.client.get(f"/api/applications/{app['application_id']}/package")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["job"]["company"], "示例科技")
        self.assertEqual(data["job"]["source_url"], "https://example.com/job")
        self.assertTrue(data["cover_letter"])
        self.assertIn("主题", data["followup_email"])
        self.assertTrue(data["checklist"])
        # 再次请求应命中缓存，不再重新生成
        second = self.client.get(f"/api/applications/{app['application_id']}/package")
        self.assertEqual(second.json()["letter_source"], "cached")

    def test_package_404(self):
        response = self.client.get("/api/applications/not-exist/package")
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
