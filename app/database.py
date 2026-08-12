from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Iterable

from .models import ActiveTimer, Project, StudySession


def default_database_path() -> Path:
    base = Path(os.environ.get("APPDATA", Path.home() / ".focusflow")) / "FocusFlow"
    base.mkdir(parents=True, exist_ok=True)
    return base / "focusflow.db"


class Database:
    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path else default_database_path()
        self.connection = sqlite3.connect(self.path)
        self.connection.row_factory = sqlite3.Row
        self.initialize()

    def initialize(self) -> None:
        self.connection.executescript(
            """
            PRAGMA foreign_keys = ON;
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL COLLATE NOCASE,
                color TEXT NOT NULL,
                is_archived INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS study_sessions (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id),
                mode TEXT NOT NULL CHECK(mode IN ('stopwatch', 'countdown')),
                planned_seconds INTEGER,
                actual_seconds INTEGER NOT NULL,
                started_at REAL NOT NULL,
                ended_at REAL NOT NULL,
                completed INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS active_timer_state (
                singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                project_id TEXT NOT NULL REFERENCES projects(id),
                mode TEXT NOT NULL CHECK(mode IN ('stopwatch', 'countdown')),
                started_at REAL NOT NULL,
                session_started_at REAL NOT NULL,
                target_end_at REAL,
                elapsed_before_pause REAL NOT NULL DEFAULT 0,
                status TEXT NOT NULL CHECK(status IN ('running', 'paused')),
                saved_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_sessions_started_at ON study_sessions(started_at DESC);
            CREATE UNIQUE INDEX IF NOT EXISTS idx_active_project_names
                ON projects(name COLLATE NOCASE) WHERE is_archived = 0;
            """
        )
        columns = {row["name"] for row in self.connection.execute("PRAGMA table_info(active_timer_state)")}
        if "session_started_at" not in columns:
            self.connection.execute("ALTER TABLE active_timer_state ADD COLUMN session_started_at REAL")
            self.connection.execute("UPDATE active_timer_state SET session_started_at = started_at WHERE session_started_at IS NULL")
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()

    def create_project(self, project: Project) -> None:
        self.connection.execute(
            "INSERT INTO projects (id, name, color, is_archived, created_at) VALUES (?, ?, ?, ?, ?)",
            (project.id, project.name, project.color, project.is_archived, project.created_at),
        )
        self.connection.commit()

    def list_projects(self, include_archived: bool = False) -> list[Project]:
        where = "" if include_archived else "WHERE is_archived = 0"
        rows = self.connection.execute(
            f"SELECT * FROM projects {where} ORDER BY is_archived, name COLLATE NOCASE"  # no user input
        ).fetchall()
        return [self._project(row) for row in rows]

    def get_project(self, project_id: str) -> Project | None:
        row = self.connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return self._project(row) if row else None

    def rename_project(self, project_id: str, name: str) -> None:
        self.connection.execute("UPDATE projects SET name = ? WHERE id = ?", (name, project_id))
        self.connection.commit()

    def set_project_archived(self, project_id: str, archived: bool) -> None:
        self.connection.execute("UPDATE projects SET is_archived = ? WHERE id = ?", (archived, project_id))
        self.connection.commit()

    def add_session(self, session: StudySession) -> None:
        self.connection.execute(
            """INSERT INTO study_sessions
            (id, project_id, mode, planned_seconds, actual_seconds, started_at, ended_at, completed)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (session.id, session.project_id, session.mode, session.planned_seconds,
             session.actual_seconds, session.started_at, session.ended_at, session.completed),
        )
        self.connection.commit()

    def recent_sessions(self, limit: int = 8) -> list[StudySession]:
        rows = self.connection.execute(
            """SELECT s.*, p.name AS project_name FROM study_sessions s
            JOIN projects p ON p.id = s.project_id
            ORDER BY s.ended_at DESC LIMIT ?""", (limit,)
        ).fetchall()
        return [self._session(row) for row in rows]

    def save_active(self, timer: ActiveTimer) -> None:
        self.connection.execute(
            """INSERT INTO active_timer_state
            (singleton, project_id, mode, started_at, session_started_at, target_end_at, elapsed_before_pause, status, saved_at)
            VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(singleton) DO UPDATE SET
            project_id=excluded.project_id, mode=excluded.mode, started_at=excluded.started_at,
            session_started_at=excluded.session_started_at, target_end_at=excluded.target_end_at, elapsed_before_pause=excluded.elapsed_before_pause,
            status=excluded.status, saved_at=excluded.saved_at""",
            (timer.project_id, timer.mode, timer.started_at, timer.session_started_at, timer.target_end_at,
             timer.elapsed_before_pause, timer.status, timer.saved_at),
        )
        self.connection.commit()

    def load_active(self) -> ActiveTimer | None:
        row = self.connection.execute("SELECT * FROM active_timer_state WHERE singleton = 1").fetchone()
        if not row:
            return None
        return ActiveTimer(
            project_id=row["project_id"], mode=row["mode"], started_at=row["started_at"], session_started_at=row["session_started_at"],
            target_end_at=row["target_end_at"], elapsed_before_pause=row["elapsed_before_pause"],
            status=row["status"], saved_at=row["saved_at"],
        )

    def clear_active(self) -> None:
        self.connection.execute("DELETE FROM active_timer_state WHERE singleton = 1")
        self.connection.commit()

    @staticmethod
    def _project(row: sqlite3.Row) -> Project:
        return Project(row["id"], row["name"], row["color"], bool(row["is_archived"]), row["created_at"])

    @staticmethod
    def _session(row: sqlite3.Row) -> StudySession:
        return StudySession(
            row["id"], row["project_id"], row["project_name"], row["mode"], row["planned_seconds"],
            row["actual_seconds"], row["started_at"], row["ended_at"], bool(row["completed"]),
        )
