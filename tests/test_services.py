from __future__ import annotations

import time

from app.services import ProjectService, TimerService, format_duration, today_total_seconds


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
