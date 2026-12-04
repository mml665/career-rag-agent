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


class InterviewApiTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
