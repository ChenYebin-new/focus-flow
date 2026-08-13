from __future__ import annotations

import time

from app.services import ProjectService, TimerService, format_duration, today_total_seconds
from app.services import LONG_BREAK_SECONDS, SHORT_BREAK_SECONDS, SettingsService, natural_week_start, weekly_day_totals
from app.models import StudySession
from datetime import datetime, timedelta


class Clock:
    def __init__(self) -> None:
        self.wall = time.time()
        self.steady = 0.0

    def now(self) -> float:
        return self.wall

    def monotonic(self) -> float:
        return self.steady

    def advance(self, seconds: float) -> None:
        self.wall += seconds
        self.steady += seconds


def create_project(database, clock):
    return ProjectService(database, clock.now).create("Python 学习")


def test_project_validation_and_archiving(database):
    clock = Clock()
    projects = ProjectService(database, clock.now)
    project = projects.create("  Python 学习  ")
    assert project.name == "Python 学习"
    try:
        projects.create("Python 学习")
    except ValueError as error:
        assert "同名" in str(error)
    else:
        raise AssertionError("Expected duplicate active project validation")
    database.set_project_archived(project.id, True)
    recreated = projects.create("Python 学习")
    assert recreated.name == "Python 学习"


def test_stopwatch_pause_resume_and_save(database):
    clock = Clock()
    project = create_project(database, clock)
    timer = TimerService(database, clock.now, clock.monotonic)
    timer.start(project.id, "stopwatch")
    clock.advance(120)
    assert timer.elapsed_seconds() == 120
    timer.pause()
    clock.advance(500)
    assert timer.elapsed_seconds() == 120
    timer.resume()
    clock.advance(30)
    session = timer.finish()
    assert session and session.actual_seconds == 150
    assert not session.completed
    assert database.load_active() is None


def test_countdown_auto_completes(database):
    clock = Clock()
    project = create_project(database, clock)
    timer = TimerService(database, clock.now, clock.monotonic)
    timer.start(project.id, "countdown", 60)
    clock.advance(59)
    assert timer.remaining_seconds() == 1
    assert timer.poll() is None
    clock.advance(1)
    session = timer.poll()
    assert session and session.completed
    assert session.planned_seconds == 60
    assert session.actual_seconds == 60


def test_countdown_pause_preserves_remaining_time(database):
    clock = Clock()
    project = create_project(database, clock)
    timer = TimerService(database, clock.now, clock.monotonic)
    timer.start(project.id, "countdown", 120)
    clock.advance(45)
    timer.pause()
    assert timer.remaining_seconds() == 75
    clock.advance(100)
    assert timer.remaining_seconds() == 75
    timer.resume()
    clock.advance(75)
    session = timer.poll()
    assert session and session.completed and session.actual_seconds == 120


def test_interrupted_timer_can_finish_at_last_durable_save(database):
    clock = Clock()
    project = create_project(database, clock)
    timer = TimerService(database, clock.now, clock.monotonic)
    timer.start(project.id, "stopwatch")
    clock.advance(40)
    timer.persist()
    clock.advance(400)
    restored = TimerService(database, clock.now, clock.monotonic)
    session = restored.finish_at_last_save()
    assert session and session.actual_seconds == 40


def test_format_and_today_total(database):
    clock = Clock()
    project = create_project(database, clock)
    timer = TimerService(database, clock.now, clock.monotonic)
    timer.start(project.id, "stopwatch")
    clock.advance(90)
    session = timer.finish()
    assert format_duration(3661) == "01:01:01"
    assert today_total_seconds([session]) == 90


def test_pomodoro_breaks_are_saved_but_not_counted_as_study(database):
    clock = Clock()
    project = create_project(database, clock)
    timer = TimerService(database, clock.now, clock.monotonic)
    timer.start_pomodoro_focus(project.id, 1)
    clock.advance(25 * 60)
    focus = timer.poll()
    assert focus and focus.stage == "pomodoro_focus" and focus.completed
    timer.start_break(project.id, 1)
    assert timer.active and timer.active.stage == "short_break"
    clock.advance(SHORT_BREAK_SECONDS)
    rest = timer.poll()
    assert rest and rest.stage == "short_break"
    assert today_total_seconds([focus, rest]) == 25 * 60


def test_fourth_pomodoro_selects_long_break_and_goal_is_persistent(database):
    clock = Clock(); project = create_project(database, clock); timer = TimerService(database, clock.now, clock.monotonic)
    timer.start_break(project.id, 4)
    assert timer.active and timer.active.stage == "long_break"
    assert timer.remaining_seconds() == LONG_BREAK_SECONDS
    settings = SettingsService(database)
    assert settings.daily_goal_minutes() == 120
    settings.set_daily_goal_minutes(180)
    assert settings.daily_goal_minutes() == 180


def test_expired_countdown_after_restart_records_the_full_planned_duration(database):
    clock = Clock()
    project = create_project(database, clock)
    timer = TimerService(database, clock.now, clock.monotonic)
    timer.start(project.id, "countdown", 60)
    clock.advance(80)
    restored = TimerService(database, clock.now, clock.monotonic)
    session = restored.resume_after_restart()
    assert session and session.completed
    assert session.actual_seconds == 60
    assert session.ended_at == session.started_at + 60


def test_pomodoro_state_persists_pending_stage(database):
    clock = Clock()
    project = create_project(database, clock)
    database.save_pomodoro_state(project.id, 4, "long_break", 123.0)
    assert database.load_pomodoro_state() == (project.id, 4, "long_break")
    database.clear_pomodoro_state()
    assert database.load_pomodoro_state() is None


def test_natural_week_is_monday_to_sunday_and_excludes_other_weeks():
    now = datetime(2026, 8, 13, 10, 0, 0)  # Thursday
    monday = natural_week_start(now)
    assert monday == datetime(2026, 8, 10)

    def session(day_offset: int, seconds: int) -> StudySession:
        timestamp = (monday + timedelta(days=day_offset, hours=1)).timestamp()
        return StudySession(str(day_offset), "p", "项目", "study_stopwatch", None, seconds, timestamp, timestamp + seconds, True)

    totals = weekly_day_totals([session(-1, 100), session(0, 60), session(2, 120), session(6, 180), session(7, 240)], now)
    assert totals == [60, 0, 120, 0, 0, 0, 180]
