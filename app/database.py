from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from .models import ActiveTimer, Project, StudySession
from .runtime import application_root, is_portable


def default_database_path(application_directory: Path | None = None) -> Path:
    """Return the local database path without moving or replacing old data."""
    root = application_directory or application_root()
    if is_portable(root):
        base = root / "data"
    else:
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
        self.connection.execute("PRAGMA foreign_keys = ON")
        self._create_projects()
        self._migrate_sessions()
        self._migrate_active_timer()
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS pomodoro_state (
                singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                project_id TEXT REFERENCES projects(id),
                round_number INTEGER NOT NULL DEFAULT 1,
                pending_stage TEXT,
                updated_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_sessions_started_at ON study_sessions(started_at DESC);
            CREATE UNIQUE INDEX IF NOT EXISTS idx_active_project_names
                ON projects(name COLLATE NOCASE) WHERE is_archived = 0;
            """
        )
        self.connection.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('daily_goal_minutes', '120')"
        )
        self.connection.commit()

    def _create_projects(self) -> None:
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, color TEXT NOT NULL,
                is_archived INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL
            )"""
        )

    def _migrate_sessions(self) -> None:
        columns = self._columns("study_sessions")
        if not columns:
            self._create_sessions()
            return
        if "stage" in columns:
            return
        self.connection.execute("ALTER TABLE study_sessions RENAME TO study_sessions_legacy")
        # The legacy index keeps its name after the table rename. Drop it so the
        # index created during initialize targets the new table, not the legacy one.
        self.connection.execute("DROP INDEX IF EXISTS idx_sessions_started_at")
        self._create_sessions()
        self.connection.execute(
            """INSERT INTO study_sessions
            (id, project_id, stage, planned_seconds, actual_seconds, started_at, ended_at, completed, pomodoro_round)
            SELECT id, project_id,
              CASE mode WHEN 'countdown' THEN 'study_countdown' ELSE 'study_stopwatch' END,
              planned_seconds, actual_seconds, started_at, ended_at, completed, NULL
            FROM study_sessions_legacy"""
        )
        self.connection.execute("DROP TABLE study_sessions_legacy")

    def _create_sessions(self) -> None:
        self.connection.execute(
            """CREATE TABLE study_sessions (
                id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
                stage TEXT NOT NULL, planned_seconds INTEGER, actual_seconds INTEGER NOT NULL,
                started_at REAL NOT NULL, ended_at REAL NOT NULL, completed INTEGER NOT NULL DEFAULT 0,
                pomodoro_round INTEGER
            )"""
        )

    def _migrate_active_timer(self) -> None:
        columns = self._columns("active_timer_state")
        if not columns:
            self._create_active_timer()
            return
        if "stage" in columns:
            return
        self.connection.execute("ALTER TABLE active_timer_state RENAME TO active_timer_state_legacy")
        self._create_active_timer()
        session_started = "session_started_at" if "session_started_at" in columns else "started_at"
        self.connection.execute(
            f"""INSERT INTO active_timer_state
            (singleton, project_id, stage, started_at, session_started_at, target_end_at,
             elapsed_before_pause, status, saved_at, pomodoro_round)
            SELECT singleton, project_id,
              CASE mode WHEN 'countdown' THEN 'study_countdown' ELSE 'study_stopwatch' END,
              started_at, {session_started}, target_end_at, elapsed_before_pause, status, saved_at, NULL
            FROM active_timer_state_legacy"""
        )
        self.connection.execute("DROP TABLE active_timer_state_legacy")

    def _create_active_timer(self) -> None:
        self.connection.execute(
            """CREATE TABLE active_timer_state (
                singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                project_id TEXT NOT NULL REFERENCES projects(id), stage TEXT NOT NULL,
                started_at REAL NOT NULL, session_started_at REAL NOT NULL, target_end_at REAL,
                elapsed_before_pause REAL NOT NULL DEFAULT 0, status TEXT NOT NULL,
                saved_at REAL NOT NULL, pomodoro_round INTEGER
            )"""
        )

    def _columns(self, table: str) -> set[str]:
        return {row["name"] for row in self.connection.execute(f"PRAGMA table_info({table})")}

    def close(self) -> None:
        self.connection.close()

    def create_project(self, project: Project) -> None:
        self.connection.execute("INSERT INTO projects VALUES (?, ?, ?, ?, ?)",
                                (project.id, project.name, project.color, project.is_archived, project.created_at))
        self.connection.commit()

    def list_projects(self, include_archived: bool = False) -> list[Project]:
        where = "" if include_archived else "WHERE is_archived = 0"
        rows = self.connection.execute(f"SELECT * FROM projects {where} ORDER BY is_archived, name COLLATE NOCASE").fetchall()
        return [Project(row["id"], row["name"], row["color"], bool(row["is_archived"]), row["created_at"]) for row in rows]

    def get_project(self, project_id: str) -> Project | None:
        row = self.connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return Project(row["id"], row["name"], row["color"], bool(row["is_archived"]), row["created_at"]) if row else None

    def rename_project(self, project_id: str, name: str) -> None:
        self.connection.execute("UPDATE projects SET name = ? WHERE id = ?", (name, project_id)); self.connection.commit()

    def set_project_archived(self, project_id: str, archived: bool) -> None:
        self.connection.execute("UPDATE projects SET is_archived = ? WHERE id = ?", (archived, project_id)); self.connection.commit()

    def add_session(self, session: StudySession) -> None:
        self.connection.execute(
            "INSERT INTO study_sessions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (session.id, session.project_id, session.stage, session.planned_seconds, session.actual_seconds,
             session.started_at, session.ended_at, session.completed, session.pomodoro_round),
        ); self.connection.commit()

    def recent_sessions(self, limit: int = 12) -> list[StudySession]:
        rows = self.connection.execute(
            """SELECT s.*, p.name AS project_name FROM study_sessions s JOIN projects p ON p.id=s.project_id
            ORDER BY s.ended_at DESC LIMIT ?""", (limit,)).fetchall()
        return [self._session(row) for row in rows]

    def sessions_since(self, timestamp: float) -> list[StudySession]:
        rows = self.connection.execute(
            """SELECT s.*, p.name AS project_name FROM study_sessions s JOIN projects p ON p.id=s.project_id
            WHERE s.started_at >= ? ORDER BY s.started_at""", (timestamp,)).fetchall()
        return [self._session(row) for row in rows]

    def save_active(self, timer: ActiveTimer) -> None:
        self.connection.execute(
            """INSERT INTO active_timer_state VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(singleton) DO UPDATE SET project_id=excluded.project_id, stage=excluded.stage,
            started_at=excluded.started_at, session_started_at=excluded.session_started_at,
            target_end_at=excluded.target_end_at, elapsed_before_pause=excluded.elapsed_before_pause,
            status=excluded.status, saved_at=excluded.saved_at, pomodoro_round=excluded.pomodoro_round""",
            (timer.project_id, timer.stage, timer.started_at, timer.session_started_at, timer.target_end_at,
             timer.elapsed_before_pause, timer.status, timer.saved_at, timer.pomodoro_round),
        ); self.connection.commit()

    def load_active(self) -> ActiveTimer | None:
        row = self.connection.execute("SELECT * FROM active_timer_state WHERE singleton=1").fetchone()
        return ActiveTimer(row["project_id"], row["stage"], row["started_at"], row["session_started_at"],
                           row["target_end_at"], row["elapsed_before_pause"], row["status"], row["saved_at"],
                           row["pomodoro_round"]) if row else None

    def clear_active(self) -> None:
        self.connection.execute("DELETE FROM active_timer_state"); self.connection.commit()

    def get_setting(self, key: str, default: str) -> str:
        row = self.connection.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self.connection.execute("INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
        self.connection.commit()

    def load_pomodoro_state(self) -> tuple[str | None, int, str | None] | None:
        row = self.connection.execute("SELECT * FROM pomodoro_state WHERE singleton = 1").fetchone()
        if not row:
            return None
        return row["project_id"], row["round_number"], row["pending_stage"]

    def save_pomodoro_state(self, project_id: str | None, round_number: int,
                            pending_stage: str | None, updated_at: float) -> None:
        self.connection.execute(
            """INSERT INTO pomodoro_state VALUES (1, ?, ?, ?, ?)
            ON CONFLICT(singleton) DO UPDATE SET project_id=excluded.project_id,
            round_number=excluded.round_number, pending_stage=excluded.pending_stage,
            updated_at=excluded.updated_at""",
            (project_id, round_number, pending_stage, updated_at),
        )
        self.connection.commit()

    def clear_pomodoro_state(self) -> None:
        self.connection.execute("DELETE FROM pomodoro_state WHERE singleton = 1")
        self.connection.commit()

    @staticmethod
    def _session(row: sqlite3.Row) -> StudySession:
        return StudySession(row["id"], row["project_id"], row["project_name"], row["stage"], row["planned_seconds"],
                            row["actual_seconds"], row["started_at"], row["ended_at"], bool(row["completed"]), row["pomodoro_round"])
