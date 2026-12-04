import base64
import json
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from api.deps import get_career_store
from api.main import app
from career_store import CareerStore
from interview_engine import InterviewEngine
from voice_engine import VoiceEngine, make_data_uri


class FakeDelta:
    def __init__(self, text="", audio=False):
        self.content = text
        self.model_extra = {"audio": {"data": base64.b64encode(b"RIFFaudio").decode()}} if audio else {}


class FakeChunk:
    def __init__(self, delta):
        self.choices = [type("Choice", (), {"delta": delta})()]


class FakeStream:
    def __init__(self, chunks):
        self._chunks = chunks

    def __iter__(self):
        return iter(self._chunks)


class FakeCompletions:
    def __init__(self, deltas):
        self._chunks = [FakeChunk(d) for d in deltas]

    def create(self, **kwargs):
        return FakeStream(self._chunks)


class FakeClient:
    def __init__(self, deltas):
        self.chat = type("Chat", (), {"completions": FakeCompletions(deltas)})()


class VoiceEngineTests(unittest.TestCase):
    def test_make_data_uri(self):
        uri = make_data_uri(b"hello")
        self.assertTrue(uri.startswith("data:audio/wav;base64,"))
        self.assertEqual(base64.b64decode(uri.split(",")[1]), b"hello")

    def test_ask_with_audio(self):
        client = FakeClient([FakeDelta("你好", audio=True), FakeDelta("世界")])
        result = VoiceEngine(client=client).ask("问题")
        self.assertEqual(result.text, "你好世界")
        self.assertTrue(result.has_audio)
        self.assertEqual(result.chunks, 1)

    def test_ask_text_only(self):
        client = FakeClient([FakeDelta("转写内容")])
        result = VoiceEngine(client=client).ask("问题", with_audio=False)
        self.assertEqual(result.text, "转写内容")
        self.assertFalse(result.has_audio)

    def test_transcribe_falls_back_to_omni(self):
        client = FakeClient([FakeDelta("我的项目用了RAG")])
        text = VoiceEngine(client=client).transcribe("data:audio/wav;base64,xxx")
        self.assertEqual(text, "我的项目用了RAG")

    def test_transcribe_prefers_asr_when_available(self):
        calls = {"asr": 0}

        engine = VoiceEngine(client=FakeClient([FakeDelta("不应走 omni")]))
        engine._transcribe_asr = lambda raw, mime, model: calls.__setitem__("asr", calls["asr"] + 1) or "ASR识别结果"
        text = engine.transcribe(make_data_uri(b"RIFF...."))
        self.assertEqual(text, "ASR识别结果")
        self.assertEqual(calls["asr"], 1)

    def test_transcribe_webm_skips_asr(self):
        calls = {"asr": 0}

        engine = VoiceEngine(client=FakeClient([FakeDelta("omni兜底")]))
        engine._transcribe_asr = lambda raw, mime, model: calls.__setitem__("asr", calls["asr"] + 1) or "不该被调用"
        text = engine.transcribe("data:audio/webm;base64,xxx")
        self.assertEqual(text, "omni兜底")
        self.assertEqual(calls["asr"], 0)

    def test_asr_format_mapping(self):
        f = VoiceEngine._asr_format
        self.assertEqual(f("audio/wav"), "wav")
        self.assertEqual(f("audio/mpeg"), "mp3")
        self.assertEqual(f("audio/unknown"), "wav")

    def test_decode_data_uri(self):
        raw = VoiceEngine._decode_data_uri(make_data_uri(b"abc123"))
        self.assertEqual(raw, b"abc123")
        self.assertEqual(VoiceEngine._decode_data_uri("bad-uri"), b"")

    def test_degraded_on_error(self):
        class BrokenClient:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        raise RuntimeError("offline")

        result = VoiceEngine(client=BrokenClient()).ask("问题")
        self.assertEqual(result.text, "")
        self.assertFalse(result.has_audio)


class EvidenceFollowupTests(unittest.TestCase):
    def test_evidence_fallback_question(self):
        engine = InterviewEngine(llm=lambda system, user: "")
        followup = engine.generate_followup(
            "AI工程师", "题目", "回答",
            evidence_context="- [项目] 用 Chroma 做 RAG 检索",
        )
        self.assertIn("Chroma", followup)
        self.assertIn("量化", followup)

    def test_evidence_prompt_contains_context(self):
        seen = {}

        def fake_llm(system, user):
            seen["user"] = user
            return '{"followup": "追问细节"}'

        engine = InterviewEngine(llm=fake_llm)
        result = engine.generate_followup("AI", "题目", "回答", evidence_context="证据内容")
        self.assertEqual(result, "追问细节")
        self.assertIn("证据内容", seen["user"])


class WorkspaceApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.gettempdir()) / "career_workspace_test.db"
        if self.tmp.exists():
            self.tmp.unlink()
        self.store = CareerStore(db_path=self.tmp)

        # 造基础数据
        with self.store._db._connect() as conn:
            conn.execute(
                "INSERT INTO job_postings (job_id,company,title,location,raw_description,created_at) "
                "VALUES ('j1','测试公司','AI工程师','北京','JD','2026-12-01')"
            )
            conn.execute(
                "INSERT INTO applications (application_id,job_id,status,submitted_at,created_at,updated_at) "
                "VALUES ('app1','j1','interview','2026-11-01','2026-11-01','2026-11-01')"
            )
        self.store.add_application_event("app1", "offer", {"salary": "20k×15"}, "已发 offer")

        app.dependency_overrides[get_career_store] = lambda: self.store
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        if self.tmp.exists():
            self.tmp.unlink()

    def test_export_and_import(self):
        export = self.client.get("/api/workspace/export")
        self.assertEqual(export.status_code, 200)
        data = json.loads(export.content)
        self.assertEqual(len(data["applications"]), 1)

        # 清空后导入
        with self.store._db._connect() as conn:
            conn.execute("DELETE FROM application_events")
            conn.execute("DELETE FROM applications")
        self.assertEqual(len(self.store.list_applications()), 0)

        response = self.client.post(
            "/api/workspace/import",
            files={"file": ("backup.json", json.dumps(data).encode(), "application/json")},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.store.list_applications()), 1)

    def test_export_csv(self):
        response = self.client.get("/api/workspace/export/csv")
        self.assertEqual(response.status_code, 200)
        text = response.content.decode("utf-8-sig")
        self.assertIn("测试公司", text)
        self.assertIn("AI工程师", text)

    def test_kanban_and_overdue(self):
        response = self.client.get("/api/workspace/kanban")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data["columns"]["interview"]), 1)
        self.assertEqual(len(data["overdue"]), 1)
        self.assertEqual(data["columns"]["interview"][0]["company"], "测试公司")

    def test_calendar(self):
        response = self.client.get("/api/workspace/calendar")
        self.assertEqual(response.status_code, 200)
        events = response.json()["events"]
        self.assertTrue(any(e["type"] == "submitted" for e in events))
        self.assertTrue(any(e["type"] == "offer" for e in events))

    def test_offers(self):
        response = self.client.get("/api/workspace/offers")
        offers = response.json()["offers"]
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]["salary"], "20k×15")

    def test_dashboard(self):
        response = self.client.get("/api/workspace/dashboard")
        data = response.json()
        self.assertEqual(data["summary"]["applications"], 1)
        self.assertEqual(data["funnel"]["interview"], 1)

    def test_voice_speak_route(self):
        import api.routes.interviews as interviews_module

        original = interviews_module._voice_engine
        interviews_module._voice_engine = VoiceEngine(
            client=FakeClient([FakeDelta("你好", audio=True)])
        )
        try:
            response = self.client.post("/api/interview/voice/speak", json={"text": "你好"})
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.json()["audio_base64"])
        finally:
            interviews_module._voice_engine = original

    def test_voice_answer_route_degraded(self):
        import api.routes.interviews as interviews_module

        original = interviews_module._voice_engine
        interviews_module._voice_engine = VoiceEngine(
            client=FakeClient([FakeDelta("")])
        )
        try:
            q = self.client.post(
                "/api/interview/questions", json={"question": "题目"}
            ).json()
            session = self.client.post(
                "/api/interview/mock",
                json={"target_role": "AI", "question_ids": [q["question_id"]]},
            ).json()
            response = self.client.post(
                f"/api/interview/mock/{session['interview_id']}/voice-answer",
                json={"question": "题目", "audio_base64": "data:audio/wav;base64,AAAA"},
            )
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.json()["degraded"])
        finally:
            interviews_module._voice_engine = original


if __name__ == "__main__":
    unittest.main()
