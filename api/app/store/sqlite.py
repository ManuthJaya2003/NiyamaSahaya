"""SQLite persistence for worker sessions and officer cases."""

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

from app.schemas.case import Case

ROOT = Path(__file__).resolve().parents[3]


class SQLiteStore:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path or os.getenv("DATABASE_PATH", ROOT / "data" / "niyamasahaya.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    language TEXT NOT NULL,
                    issue_type TEXT NOT NULL DEFAULT 'unknown',
                    facts TEXT NOT NULL DEFAULT '{}',
                    evidence TEXT NOT NULL DEFAULT '[]',
                    submitted INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS cases (
                    case_id TEXT PRIMARY KEY,
                    priority_score INTEGER NOT NULL,
                    case_json TEXT NOT NULL
                );
                """
            )
            columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(sessions)")
            }
            if "issue_type" not in columns:
                connection.execute(
                    "ALTER TABLE sessions ADD COLUMN issue_type TEXT NOT NULL DEFAULT 'unknown'"
                )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def create_session(
        self, session_id: str, language: str, issue_type: str = "unknown"
    ) -> dict[str, Any]:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO sessions (session_id, language, issue_type) VALUES (?, ?, ?)",
                (session_id, language, issue_type),
            )
        return self.get_session(session_id)  # type: ignore[return-value]

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
        if row is None:
            return None
        return {
            "session_id": row["session_id"],
            "language": row["language"],
            "issue_type": row["issue_type"],
            "facts": json.loads(row["facts"]),
            "evidence": json.loads(row["evidence"]),
            "submitted": bool(row["submitted"]),
        }

    def update_session(self, session: dict[str, Any]) -> None:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE sessions
                SET facts = ?, evidence = ?, submitted = ?
                WHERE session_id = ?
                """,
                (
                    json.dumps(session["facts"]),
                    json.dumps(session["evidence"]),
                    int(session["submitted"]),
                    session["session_id"],
                ),
            )
        if cursor.rowcount != 1:
            raise KeyError(session["session_id"])

    def save_case(self, case: Case) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO cases (case_id, priority_score, case_json)
                VALUES (?, ?, ?)
                ON CONFLICT(case_id) DO UPDATE SET
                    priority_score = excluded.priority_score,
                    case_json = excluded.case_json
                """,
                (case.case_id, case.priority.score, case.model_dump_json()),
            )

    def get_case(self, case_id: str) -> Case | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT case_json FROM cases WHERE case_id = ?", (case_id,)
            ).fetchone()
        return Case.model_validate_json(row["case_json"]) if row else None

    def list_cases(self) -> list[Case]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT case_json FROM cases ORDER BY priority_score DESC, case_id"
            ).fetchall()
        return [Case.model_validate_json(row["case_json"]) for row in rows]
