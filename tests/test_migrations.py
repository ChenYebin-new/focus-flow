from __future__ import annotations

import sqlite3

from app.database import Database


def test_v1_database_migrates_without_losing_projects_sessions_or_active_timer(tmp_path):
    path = tmp_path / "legacy.db"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT NOT NULL, color TEXT NOT NULL, is_archived INTEGER NOT NULL, created_at REAL NOT NULL);
        CREATE TABLE study_sessions (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, mode TEXT NOT NULL, planned_seconds INTEGER, actual_seconds INTEGER NOT NULL, started_at REAL NOT NULL, ended_at REAL NOT NULL, completed INTEGER NOT NULL);
        CREATE TABLE active_timer_state (singleton INTEGER PRIMARY KEY, project_id TEXT NOT NULL, mode TEXT NOT NULL, started_at REAL NOT NULL, session_started_at REAL NOT NULL, target_end_at REAL, elapsed_before_pause REAL NOT NULL, status TEXT NOT NULL, saved_at REAL NOT NULL);
        CREATE INDEX idx_sessions_started_at ON study_sessions(started_at DESC);
        INSERT INTO projects VALUES ('p1', '旧项目', '#111111', 0, 100.0);
        INSERT INTO study_sessions VALUES ('s1', 'p1', 'countdown', 1500, 1500, 100.0, 1600.0, 1);
        INSERT INTO active_timer_state VALUES (1, 'p1', 'stopwatch', 1700.0, 1700.0, NULL, 60.0, 'paused', 1760.0);
        """
    )
    connection.commit(); connection.close()
    database = Database(path)
    try:
        project = database.get_project("p1")
        session = database.recent_sessions(1)[0]
        active = database.load_active()
        assert project and project.name == "旧项目"
        assert session.stage == "study_countdown" and session.actual_seconds == 1500
        assert active and active.stage == "study_stopwatch" and active.elapsed_before_pause == 60
        assert database.get_setting("daily_goal_minutes", "") == "120"
        database.initialize()
        assert database.recent_sessions(1)[0].stage == "study_countdown"
        assert database.load_active() and database.load_active().stage == "study_stopwatch"
        indexes = {row["name"] for row in database.connection.execute("PRAGMA index_list(study_sessions)")}
        assert "idx_sessions_started_at" in indexes
    finally:
        database.close()
