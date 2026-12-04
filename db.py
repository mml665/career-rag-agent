from __future__ import annotations

import json
import sqlite3
from pathlib import Path


# Fields that are stored as JSON arrays/objects in SQLite
_JSON_FIELDS: dict[str, set[str]] = {
    "profile_evidence": set(),
    "job_postings": {"required_skills", "preferred_skills", "internship_requirements"},
    "match_analyses": {
        "matched_requirements",
        "missing_requirements",
        "matched_preferred_skills",
        "missing_preferred_skills",
        "evidence_ids",
        "evidence_map",
        "resume_suggestions",
        "semantic_evidence_ids",
        "suggestion_cards",
        "risk_flags",
    },
    "match_feedback": set(),
    "resume_versions": set(),
    "applications": set(),
    "rag_history": {"sources"},
    "agent_runs": {"context", "memory_snapshot"},
    "agent_tool_calls": {"tool_input"},
    "interview_questions": {"tags", "reference_points"},
    "interview_answers": {"self_rating_tags"},
    "mock_interviews": {"question_ids", "report", "dimension_scores"},
    "mock_interview_turns": {"followups", "scores", "highlights", "improvements"},
    "application_events": {"payload"},
}

_BOOL_FIELDS: dict[str, set[str]] = {
    "profile_evidence": {"verified"},
    "match_analyses": {"is_stale"},
    "agent_runs": {"success"},
}


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS candidate_profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    name TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    city TEXT NOT NULL DEFAULT '',
    target_role TEXT NOT NULL DEFAULT '',
    preferred_locations TEXT NOT NULL DEFAULT '',
    homepage TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS profile_evidence (
    evidence_id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    content TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    source_file TEXT NOT NULL DEFAULT '',
    source_page INTEGER,
    verified INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS job_postings (
    job_id TEXT PRIMARY KEY,
    company TEXT NOT NULL,
    title TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    raw_description TEXT NOT NULL,
    source_url TEXT NOT NULL DEFAULT '',
    required_skills TEXT NOT NULL DEFAULT '[]',
    preferred_skills TEXT NOT NULL DEFAULT '[]',
    internship_requirements TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS match_analyses (
    analysis_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    score REAL NOT NULL DEFAULT 0.0,
    matched_requirements TEXT NOT NULL DEFAULT '[]',
    missing_requirements TEXT NOT NULL DEFAULT '[]',
    matched_preferred_skills TEXT NOT NULL DEFAULT '[]',
    missing_preferred_skills TEXT NOT NULL DEFAULT '[]',
    evidence_ids TEXT NOT NULL DEFAULT '[]',
    evidence_map TEXT NOT NULL DEFAULT '{}',
    resume_suggestions TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT '',
    analysis_type TEXT NOT NULL DEFAULT 'keyword',
    keyword_score REAL,
    semantic_score REAL,
    semantic_evidence_ids TEXT NOT NULL DEFAULT '[]',
    model_explanation TEXT NOT NULL DEFAULT '',
    is_stale INTEGER NOT NULL DEFAULT 0,
    invalidated_at TEXT NOT NULL DEFAULT '',
    suggestion_cards TEXT NOT NULL DEFAULT '[]',
    risk_flags TEXT NOT NULL DEFAULT '[]',
    FOREIGN KEY (job_id) REFERENCES job_postings(job_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS match_feedback (
    feedback_id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL,
    rating TEXT NOT NULL,
    issue_type TEXT NOT NULL DEFAULT '',
    comment TEXT NOT NULL DEFAULT '',
    correction TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (analysis_id) REFERENCES match_analyses(analysis_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS applications (
    application_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'planned',
    analysis_id TEXT NOT NULL DEFAULT '',
    resume_version TEXT NOT NULL DEFAULT '',
    resume_version_id TEXT NOT NULL DEFAULT '',
    submitted_at TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (job_id) REFERENCES job_postings(job_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS resume_versions (
    version_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    name TEXT NOT NULL,
    content TEXT NOT NULL,
    target_category TEXT NOT NULL DEFAULT 'project',
    fit_assessment TEXT NOT NULL DEFAULT '',
    evidence_basis TEXT NOT NULL DEFAULT '',
    gap_notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (job_id) REFERENCES job_postings(job_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS rag_history (
    history_id TEXT PRIMARY KEY,
    time TEXT NOT NULL,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    sources TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS agent_memories (
    memory_id TEXT PRIMARY KEY,
    memory_type TEXT NOT NULL DEFAULT 'preference',
    content TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    confidence REAL NOT NULL DEFAULT 1.0,
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS agent_runs (
    run_id TEXT PRIMARY KEY,
    user_message TEXT NOT NULL,
    final_answer TEXT NOT NULL DEFAULT '',
    success INTEGER NOT NULL DEFAULT 1,
    error TEXT NOT NULL DEFAULT '',
    tool_call_count INTEGER NOT NULL DEFAULT 0,
    latency_ms INTEGER NOT NULL DEFAULT 0,
    model TEXT NOT NULL DEFAULT '',
    context TEXT NOT NULL DEFAULT '{}',
    memory_snapshot TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS agent_tool_calls (
    call_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    tool_input TEXT NOT NULL DEFAULT '{}',
    tool_output TEXT NOT NULL DEFAULT '',
    latency_ms INTEGER NOT NULL DEFAULT 0,
    error_message TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (run_id) REFERENCES agent_runs(run_id) ON DELETE CASCADE
);

-- 面试题库：沉淀题目、考察点与参考答案
CREATE TABLE IF NOT EXISTS interview_questions (
    question_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'technical',
    difficulty TEXT NOT NULL DEFAULT 'medium',
    question TEXT NOT NULL,
    reference_points TEXT NOT NULL DEFAULT '[]',
    tags TEXT NOT NULL DEFAULT '[]',
    source TEXT NOT NULL DEFAULT 'manual',
    created_at TEXT NOT NULL DEFAULT ''
);

-- 面试作答记录：练习答案、自评与 AI 反馈
CREATE TABLE IF NOT EXISTS interview_answers (
    answer_id TEXT PRIMARY KEY,
    question_id TEXT NOT NULL,
    answer TEXT NOT NULL,
    self_rating INTEGER NOT NULL DEFAULT 0,
    self_rating_tags TEXT NOT NULL DEFAULT '[]',
    ai_score REAL,
    ai_feedback TEXT NOT NULL DEFAULT '',
    review_notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (question_id) REFERENCES interview_questions(question_id) ON DELETE CASCADE
);

-- 模拟面试会话：一次完整面试
CREATE TABLE IF NOT EXISTS mock_interviews (
    interview_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL DEFAULT '',
    target_role TEXT NOT NULL DEFAULT '',
    interview_type TEXT NOT NULL DEFAULT 'technical',
    status TEXT NOT NULL DEFAULT 'in_progress',
    question_ids TEXT NOT NULL DEFAULT '[]',
    current_index INTEGER NOT NULL DEFAULT 0,
    dimension_scores TEXT NOT NULL DEFAULT '{}',
    total_score REAL,
    report TEXT NOT NULL DEFAULT '{}',
    summary TEXT NOT NULL DEFAULT '',
    mode TEXT NOT NULL DEFAULT 'candidate',
    candidate_name TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);

-- 模拟面试轮次：每轮问答、追问与评分
CREATE TABLE IF NOT EXISTS mock_interview_turns (
    turn_id TEXT PRIMARY KEY,
    interview_id TEXT NOT NULL,
    step_index INTEGER NOT NULL DEFAULT 0,
    question TEXT NOT NULL,
    answer TEXT NOT NULL DEFAULT '',
    followups TEXT NOT NULL DEFAULT '[]',
    scores TEXT NOT NULL DEFAULT '{}',
    feedback TEXT NOT NULL DEFAULT '',
    highlights TEXT NOT NULL DEFAULT '[]',
    improvements TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (interview_id) REFERENCES mock_interviews(interview_id) ON DELETE CASCADE
);

-- 投递事件：状态流转、面试轮次、跟进提醒
CREATE TABLE IF NOT EXISTS application_events (
    event_id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL,
    event_type TEXT NOT NULL DEFAULT 'status_change',
    payload TEXT NOT NULL DEFAULT '{}',
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (application_id) REFERENCES applications(application_id) ON DELETE CASCADE
);
"""


class ClosingConnection(sqlite3.Connection):
    """SQLite connection that closes after context-manager commit/rollback."""

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        try:
            return bool(super().__exit__(exc_type, exc_value, traceback))
        finally:
            self.close()


class Database:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), factory=ClosingConnection)
        conn.execute("PRAGMA foreign_keys = ON")
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA_SQL)
            self._ensure_column(conn, "match_analyses", "suggestion_cards", "TEXT NOT NULL DEFAULT '[]'")
            self._ensure_column(conn, "match_analyses", "risk_flags", "TEXT NOT NULL DEFAULT '[]'")
            self._ensure_column(conn, "mock_interviews", "mode", "TEXT NOT NULL DEFAULT 'candidate'")
            self._ensure_column(conn, "mock_interviews", "candidate_name", "TEXT NOT NULL DEFAULT ''")

    @staticmethod
    def _ensure_column(
        conn: sqlite3.Connection,
        table: str,
        column: str,
        definition: str,
    ) -> None:
        columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        if column not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    # ---- CandidateProfile (singleton) ----

    def get_profile(self) -> dict:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM candidate_profile WHERE id = 1").fetchone()
            if row is None:
                return {}
            row_dict = dict(row)
            row_dict.pop("id", None)
            return self._row_to_dict("candidate_profile", row_dict)

    def save_profile(self, data: dict) -> dict:
        fields = data.copy()
        row = self._dict_to_row("candidate_profile", fields)
        with self._connect() as conn:
            conn.execute("DELETE FROM candidate_profile WHERE id = 1")
            cols = list(row.keys())
            placeholders = ", ".join(["?"] * len(cols))
            col_names = ", ".join(cols)
            conn.execute(
                f"INSERT INTO candidate_profile (id, {col_names}) VALUES (1, {placeholders})",
                [row[c] for c in cols],
            )
        return fields

    # ---- ProfileEvidence ----

    def list_evidence(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM profile_evidence ORDER BY created_at").fetchall()
            return [self._row_to_dict("profile_evidence", dict(r)) for r in rows]

    def add_evidence(self, data: dict) -> dict:
        row = self._dict_to_row("profile_evidence", data)
        cols = list(row.keys())
        placeholders = ", ".join(["?"] * len(cols))
        col_names = ", ".join(cols)
        with self._connect() as conn:
            conn.execute(
                f"INSERT INTO profile_evidence ({col_names}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
        return data

    def update_evidence(self, evidence_id: str, data: dict) -> dict:
        row = self._dict_to_row("profile_evidence", data)
        set_clause = ", ".join(f"{k} = ?" for k in row)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE profile_evidence SET {set_clause} WHERE evidence_id = ?",
                [*row.values(), evidence_id],
            )
        return data

    def delete_evidence(self, evidence_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM profile_evidence WHERE evidence_id = ?", (evidence_id,))
            return cursor.rowcount > 0

    # ---- JobPosting ----

    def list_jobs(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM job_postings ORDER BY created_at").fetchall()
            return [self._row_to_dict("job_postings", dict(r)) for r in rows]

    def add_job(self, data: dict) -> dict:
        row = self._dict_to_row("job_postings", data)
        cols = list(row.keys())
        placeholders = ", ".join(["?"] * len(cols))
        col_names = ", ".join(cols)
        with self._connect() as conn:
            conn.execute(
                f"INSERT INTO job_postings ({col_names}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
        return data

    def delete_job(self, job_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM job_postings WHERE job_id = ?", (job_id,))
            return cursor.rowcount > 0

    # ---- MatchAnalysis ----

    def list_analyses(self, job_id: str | None = None) -> list[dict]:
        with self._connect() as conn:
            if job_id is None:
                rows = conn.execute("SELECT * FROM match_analyses ORDER BY created_at").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM match_analyses WHERE job_id = ? ORDER BY created_at",
                    (job_id,),
                ).fetchall()
            return [self._row_to_dict("match_analyses", dict(r)) for r in rows]

    def add_analysis(self, data: dict) -> dict:
        row = self._dict_to_row("match_analyses", data)
        cols = list(row.keys())
        placeholders = ", ".join(["?"] * len(cols))
        col_names = ", ".join(cols)
        with self._connect() as conn:
            conn.execute(
                f"INSERT INTO match_analyses ({col_names}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
        return data

    def update_analysis(self, analysis_id: str, data: dict) -> dict:
        row = self._dict_to_row("match_analyses", data)
        set_clause = ", ".join(f"{k} = ?" for k in row)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE match_analyses SET {set_clause} WHERE analysis_id = ?",
                [*row.values(), analysis_id],
            )
        return data

    def delete_analysis(self, analysis_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM match_analyses WHERE analysis_id = ?", (analysis_id,)
            )
            return cursor.rowcount > 0

    # ---- MatchFeedback ----

    def list_match_feedback(self, analysis_id: str | None = None) -> list[dict]:
        with self._connect() as conn:
            if analysis_id is None:
                rows = conn.execute(
                    "SELECT * FROM match_feedback ORDER BY created_at DESC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM match_feedback WHERE analysis_id = ? ORDER BY created_at DESC",
                    (analysis_id,),
                ).fetchall()
            return [self._row_to_dict("match_feedback", dict(r)) for r in rows]

    def add_match_feedback(self, data: dict) -> dict:
        row = self._dict_to_row("match_feedback", data)
        cols = list(row.keys())
        placeholders = ", ".join(["?"] * len(cols))
        col_names = ", ".join(cols)
        with self._connect() as conn:
            conn.execute(
                f"INSERT INTO match_feedback ({col_names}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
        return data

    def invalidate_all_analyses(self) -> None:
        from datetime import datetime

        timestamp = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            conn.execute(
                "UPDATE match_analyses SET is_stale = 1, invalidated_at = ? WHERE is_stale = 0",
                (timestamp,),
            )

    # ---- ResumeVersion ----

    def list_versions(self, job_id: str | None = None) -> list[dict]:
        with self._connect() as conn:
            if job_id is None:
                rows = conn.execute("SELECT * FROM resume_versions ORDER BY created_at").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM resume_versions WHERE job_id = ? ORDER BY created_at",
                    (job_id,),
                ).fetchall()
            return [self._row_to_dict("resume_versions", dict(r)) for r in rows]

    def add_version(self, data: dict) -> dict:
        row = self._dict_to_row("resume_versions", data)
        cols = list(row.keys())
        placeholders = ", ".join(["?"] * len(cols))
        col_names = ", ".join(cols)
        with self._connect() as conn:
            conn.execute(
                f"INSERT INTO resume_versions ({col_names}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
        return data

    def delete_version(self, version_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM resume_versions WHERE version_id = ?", (version_id,)
            )
            if cursor.rowcount > 0:
                conn.execute(
                    "UPDATE applications SET resume_version_id = '' WHERE resume_version_id = ?",
                    (version_id,),
                )
                return True
            return False

    # ---- ApplicationRecord ----

    def list_applications(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM applications ORDER BY created_at").fetchall()
            return [self._row_to_dict("applications", dict(r)) for r in rows]

    def add_application(self, data: dict) -> dict:
        row = self._dict_to_row("applications", data)
        cols = list(row.keys())
        placeholders = ", ".join(["?"] * len(cols))
        col_names = ", ".join(cols)
        with self._connect() as conn:
            conn.execute(
                f"INSERT INTO applications ({col_names}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
        return data

    def update_application(self, application_id: str, data: dict) -> dict:
        row = self._dict_to_row("applications", data)
        set_clause = ", ".join(f"{k} = ?" for k in row)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE applications SET {set_clause} WHERE application_id = ?",
                [*row.values(), application_id],
            )
        return data

    def delete_application(self, application_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM applications WHERE application_id = ?", (application_id,)
            )
            return cursor.rowcount > 0

    # ---- rag_history ----

    def list_history(self, limit: int | None = None) -> list[dict]:
        with self._connect() as conn:
            if limit is None:
                rows = conn.execute("SELECT * FROM rag_history ORDER BY time DESC").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM rag_history ORDER BY time DESC LIMIT ?", (limit,)
                ).fetchall()
            return [self._row_to_dict("rag_history", dict(r)) for r in rows]

    def add_history(self, data: dict) -> dict:
        row = self._dict_to_row("rag_history", data)
        cols = list(row.keys())
        placeholders = ", ".join(["?"] * len(cols))
        col_names = ", ".join(cols)
        with self._connect() as conn:
            conn.execute(
                f"INSERT INTO rag_history ({col_names}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
        return data

    def delete_history(self, history_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM rag_history WHERE history_id = ?", (history_id,)
            )
            return cursor.rowcount > 0

    def clear_history(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM rag_history")

    # ---- Agent memory and audit ----

    def list_agent_memories(self, limit: int | None = None) -> list[dict]:
        with self._connect() as conn:
            if limit is None:
                rows = conn.execute(
                    "SELECT * FROM agent_memories ORDER BY updated_at DESC, created_at DESC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM agent_memories ORDER BY updated_at DESC, created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [self._row_to_dict("agent_memories", dict(r)) for r in rows]

    def add_agent_memory(self, data: dict) -> dict:
        row = self._dict_to_row("agent_memories", data)
        cols = list(row.keys())
        placeholders = ", ".join(["?"] * len(cols))
        col_names = ", ".join(cols)
        with self._connect() as conn:
            conn.execute(
                f"INSERT INTO agent_memories ({col_names}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
        return data

    def update_agent_memory(self, memory_id: str, data: dict) -> dict:
        row = self._dict_to_row("agent_memories", data)
        set_clause = ", ".join(f"{k} = ?" for k in row)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE agent_memories SET {set_clause} WHERE memory_id = ?",
                [*row.values(), memory_id],
            )
        return data

    def delete_agent_memory(self, memory_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM agent_memories WHERE memory_id = ?", (memory_id,)
            )
            return cursor.rowcount > 0

    def add_agent_run(self, data: dict) -> dict:
        row = self._dict_to_row("agent_runs", data)
        cols = list(row.keys())
        placeholders = ", ".join(["?"] * len(cols))
        col_names = ", ".join(cols)
        with self._connect() as conn:
            conn.execute(
                f"INSERT INTO agent_runs ({col_names}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
        return data

    def list_agent_runs(self, limit: int | None = 50) -> list[dict]:
        with self._connect() as conn:
            if limit is None:
                rows = conn.execute(
                    "SELECT * FROM agent_runs ORDER BY created_at DESC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM agent_runs ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [self._row_to_dict("agent_runs", dict(r)) for r in rows]

    def add_agent_tool_call(self, data: dict) -> dict:
        row = self._dict_to_row("agent_tool_calls", data)
        cols = list(row.keys())
        placeholders = ", ".join(["?"] * len(cols))
        col_names = ", ".join(cols)
        with self._connect() as conn:
            conn.execute(
                f"INSERT INTO agent_tool_calls ({col_names}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
        return data

    def list_agent_tool_calls(self, run_id: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM agent_tool_calls WHERE run_id = ? ORDER BY created_at",
                (run_id,),
            ).fetchall()
            return [self._row_to_dict("agent_tool_calls", dict(r)) for r in rows]

    # ---- Interview questions ----

    def add_interview_question(self, data: dict) -> dict:
        return self._insert("interview_questions", data)

    def list_interview_questions(
        self, job_id: str = "", category: str = ""
    ) -> list[dict]:
        clauses, params = [], []
        if job_id:
            clauses.append("job_id = ?")
            params.append(job_id)
        if category:
            clauses.append("category = ?")
            params.append(category)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM interview_questions{where} ORDER BY created_at DESC",
                params,
            ).fetchall()
            return [self._row_to_dict("interview_questions", dict(r)) for r in rows]

    def delete_interview_question(self, question_id: str) -> bool:
        return self._delete("interview_questions", "question_id", question_id)

    # ---- Interview answers ----

    def add_interview_answer(self, data: dict) -> dict:
        return self._insert("interview_answers", data)

    def list_interview_answers(self, question_id: str = "") -> list[dict]:
        where = " WHERE question_id = ?" if question_id else ""
        params = [question_id] if question_id else []
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM interview_answers{where} ORDER BY created_at DESC",
                params,
            ).fetchall()
            return [self._row_to_dict("interview_answers", dict(r)) for r in rows]

    def update_interview_answer(self, answer_id: str, data: dict) -> dict:
        return self._update("interview_answers", "answer_id", answer_id, data)

    def delete_interview_answer(self, answer_id: str) -> bool:
        return self._delete("interview_answers", "answer_id", answer_id)

    # ---- Mock interviews ----

    def add_mock_interview(self, data: dict) -> dict:
        return self._insert("mock_interviews", data)

    def get_mock_interview(self, interview_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM mock_interviews WHERE interview_id = ?", (interview_id,)
            ).fetchone()
            return self._row_to_dict("mock_interviews", dict(row)) if row else None

    def list_mock_interviews(self, limit: int = 50) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM mock_interviews ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [self._row_to_dict("mock_interviews", dict(r)) for r in rows]

    def update_mock_interview(self, interview_id: str, data: dict) -> dict:
        return self._update("mock_interviews", "interview_id", interview_id, data)

    def delete_mock_interview(self, interview_id: str) -> bool:
        return self._delete("mock_interviews", "interview_id", interview_id)

    # ---- Mock interview turns ----

    def add_mock_interview_turn(self, data: dict) -> dict:
        return self._insert("mock_interview_turns", data)

    def list_mock_interview_turns(self, interview_id: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM mock_interview_turns WHERE interview_id = ? ORDER BY step_index",
                (interview_id,),
            ).fetchall()
            return [self._row_to_dict("mock_interview_turns", dict(r)) for r in rows]

    def get_mock_interview_turn(self, turn_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM mock_interview_turns WHERE turn_id = ?", (turn_id,)
            ).fetchone()
            return self._row_to_dict("mock_interview_turns", dict(row)) if row else None

    def update_mock_interview_turn(self, turn_id: str, data: dict) -> dict | None:
        return self._update("mock_interview_turns", "turn_id", turn_id, data)

    # ---- Application events ----

    def add_application_event(self, data: dict) -> dict:
        return self._insert("application_events", data)

    def list_application_events(self, application_id: str = "") -> list[dict]:
        where = " WHERE application_id = ?" if application_id else ""
        params = [application_id] if application_id else []
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM application_events{where} ORDER BY created_at DESC",
                params,
            ).fetchall()
            return [self._row_to_dict("application_events", dict(r)) for r in rows]

    def delete_application_event(self, event_id: str) -> bool:
        return self._delete("application_events", "event_id", event_id)

    # ---- Generic CRUD helpers ----

    def _insert(self, table: str, data: dict) -> dict:
        row = self._dict_to_row(table, data)
        cols = list(row.keys())
        placeholders = ", ".join(["?"] * len(cols))
        col_names = ", ".join(cols)
        with self._connect() as conn:
            conn.execute(
                f"INSERT INTO {table} ({col_names}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
        return data

    def _update(self, table: str, key: str, key_value: str, data: dict) -> dict:
        row = self._dict_to_row(table, data)
        set_clause = ", ".join(f"{k} = ?" for k in row)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE {table} SET {set_clause} WHERE {key} = ?",
                [*row.values(), key_value],
            )
        return data

    def _delete(self, table: str, key: str, key_value: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute(f"DELETE FROM {table} WHERE {key} = ?", (key_value,))
            return cursor.rowcount > 0

    # ---- Helpers ----

    @classmethod
    def _row_to_dict(cls, table: str, row: dict) -> dict:
        json_fields = _JSON_FIELDS.get(table, set())
        bool_fields = _BOOL_FIELDS.get(table, set())
        result = {}
        for k, v in row.items():
            if k in json_fields and isinstance(v, str):
                result[k] = json.loads(v)
            elif k in bool_fields:
                result[k] = bool(v)
            else:
                result[k] = v
        return result

    @classmethod
    def _dict_to_row(cls, table: str, data: dict) -> dict:
        json_fields = _JSON_FIELDS.get(table, set())
        bool_fields = _BOOL_FIELDS.get(table, set())
        row = {}
        for k, v in data.items():
            if k in json_fields:
                row[k] = json.dumps(v, ensure_ascii=False)
            elif k in bool_fields:
                row[k] = int(v)
            else:
                row[k] = v
        return row
