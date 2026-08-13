from __future__ import annotations

import time
import uuid
from datetime import datetime, timedelta
from typing import Callable

from .database import Database
from .models import ActiveTimer, BREAK_STAGES, Project, STUDY_STAGES, StudySession, TimerStage

POMODORO_FOCUS_SECONDS = 25 * 60
SHORT_BREAK_SECONDS = 5 * 60
LONG_BREAK_SECONDS = 15 * 60


class ProjectService:
    COLORS = ("#7667F5", "#31B6A5", "#F49A72", "#AD78D4", "#E16D9D")

    def __init__(self, database: Database, now: Callable[[], float] = time.time) -> None:
        self.database, self.now = database, now

    def create(self, raw_name: str) -> Project:
        name = raw_name.strip()
        if not name:
            raise ValueError("项目名称不能为空。")
        if len(name) > 40:
            raise ValueError("项目名称不能超过 40 个字符。")
        project = Project(str(uuid.uuid4()), name, self.COLORS[len(self.database.list_projects(True)) % len(self.COLORS)], False, self.now())
        try:
            self.database.create_project(project)
        except Exception as error:
            if "UNIQUE" in str(error).upper():
                raise ValueError("已存在同名项目。") from error
            raise
        return project

    def rename(self, project_id: str, raw_name: str) -> None:
        name = raw_name.strip()
        if not name:
            raise ValueError("项目名称不能为空。")
        try:
            self.database.rename_project(project_id, name)
        except Exception as error:
            if "UNIQUE" in str(error).upper():
                raise ValueError("已存在同名项目。") from error
            raise


class SettingsService:
    def __init__(self, database: Database) -> None:
        self.database = database

    def daily_goal_minutes(self) -> int:
        return int(self.database.get_setting("daily_goal_minutes", "120"))

    def set_daily_goal_minutes(self, minutes: int) -> None:
        if not 30 <= minutes <= 720:
            raise ValueError("每日目标需在 30 至 720 分钟之间。")
        self.database.set_setting("daily_goal_minutes", str(minutes))


class TimerService:
    def __init__(self, database: Database, now: Callable[[], float] = time.time,
                 monotonic: Callable[[], float] = time.monotonic) -> None:
        self.database, self.now, self.monotonic = database, now, monotonic
        self.active = database.load_active()
        self._monotonic_anchor = monotonic() if self.active and self.active.status == "running" else None

    def start(self, project_id: str, stage: TimerStage, duration_seconds: int | None = None,
              pomodoro_round: int | None = None) -> ActiveTimer:
        # Keep v1.0 programmatic calls working while persisting the richer v1.1 stage names.
        stage = {"stopwatch": "study_stopwatch", "countdown": "study_countdown"}.get(stage, stage)
        if self.active:
            raise RuntimeError("已有正在进行的计时。")
        countdown = stage != "study_stopwatch"
        if countdown and (duration_seconds is None or duration_seconds <= 0):
            raise ValueError("倒计时需要大于零的时长。")
        current = self.now()
        self.active = ActiveTimer(project_id, stage, current, current,
                                  current + duration_seconds if countdown else None, 0, "running", current, pomodoro_round)
        self._monotonic_anchor = self.monotonic()
        self._save()
        return self.active

    def start_pomodoro_focus(self, project_id: str, round_number: int) -> ActiveTimer:
        return self.start(project_id, "pomodoro_focus", POMODORO_FOCUS_SECONDS, round_number)

    def start_break(self, project_id: str, round_number: int) -> ActiveTimer:
        stage = "long_break" if round_number == 4 else "short_break"
        duration = LONG_BREAK_SECONDS if stage == "long_break" else SHORT_BREAK_SECONDS
        return self.start(project_id, stage, duration, round_number)

    def elapsed_seconds(self) -> int:
        if not self.active:
            return 0
        if self.active.status == "paused":
            return int(self.active.elapsed_before_pause)
        if self._monotonic_anchor is not None:
            return max(0, int(self.active.elapsed_before_pause + self.monotonic() - self._monotonic_anchor))
        return max(0, int(self.active.elapsed_before_pause + self.now() - self.active.started_at))

    def remaining_seconds(self) -> int:
        if not self.active or self.active.target_end_at is None:
            return 0
        if self.active.status == "paused":
            return max(0, int(self.active.target_end_at - self.active.saved_at))
        if self._monotonic_anchor is not None:
            initial = self.active.target_end_at - self.active.started_at
            return max(0, int(initial - (self.monotonic() - self._monotonic_anchor)))
        return max(0, int(self.active.target_end_at - self.now()))

    def pause(self) -> ActiveTimer:
        if not self.active or self.active.status != "running":
            raise RuntimeError("当前没有可暂停的计时。")
        self.active.elapsed_before_pause = self.elapsed_seconds()
        self.active.status, self.active.saved_at, self._monotonic_anchor = "paused", self.now(), None
        self._save(); return self.active

    def resume(self) -> ActiveTimer:
        if not self.active or self.active.status != "paused":
            raise RuntimeError("当前没有已暂停的计时。")
        current = self.now()
        if self.active.target_end_at is not None:
            self.active.target_end_at = current + self.remaining_seconds()
        self.active.started_at, self.active.status, self.active.saved_at = current, "running", current
        self._monotonic_anchor = self.monotonic(); self._save(); return self.active

    def poll(self) -> StudySession | None:
        if self.active and self.active.status == "running" and self.active.target_end_at is not None and self.remaining_seconds() <= 0:
            return self.finish(completed=True)
        return None

    def finish(self, completed: bool = False, at: float | None = None) -> StudySession | None:
        if not self.active:
            return None
        current, active = at if at is not None else self.now(), self.active
        elapsed = self.elapsed_seconds()
        planned = elapsed + self.remaining_seconds() if active.target_end_at is not None else None
        if completed and planned is not None:
            elapsed = planned
        project = self.database.get_project(active.project_id)
        if not project:
            raise RuntimeError("计时项目不存在。")
        session = StudySession(str(uuid.uuid4()), active.project_id, project.name, active.stage, planned,
                               max(0, elapsed), active.session_started_at, current, completed, active.pomodoro_round)
        self.database.add_session(session)
        self.active, self._monotonic_anchor = None, None
        self.database.clear_active()
        return session

    def discard(self) -> None:
        self.active, self._monotonic_anchor = None, None
        self.database.clear_active()

    def resume_after_restart(self) -> StudySession | None:
        if not self.active:
            return None
        if self.active.status == "running" and self.active.target_end_at and self.now() >= self.active.target_end_at:
            return self.finish(completed=True, at=self.active.target_end_at)
        self._monotonic_anchor = self.monotonic()
        self._save(); return None

    def finish_at_last_save(self) -> StudySession | None:
        if not self.active:
            return None
        if self.active.status == "running":
            self.active.elapsed_before_pause += max(0, self.active.saved_at - self.active.started_at)
            self.active.status = "paused"
        return self.finish(False, self.active.saved_at)

    def persist(self) -> None:
        if self.active:
            self._save()

    def _save(self) -> None:
        assert self.active
        if self.active.status == "running":
            self.active.elapsed_before_pause = self.elapsed_seconds()
            self.active.started_at = self.now()
            self._monotonic_anchor = self.monotonic()
        self.active.saved_at = self.now()
        self.database.save_active(self.active)


def format_duration(seconds: int) -> str:
    hours, remainder = divmod(max(0, int(seconds)), 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def study_total_seconds(sessions: list[StudySession]) -> int:
    return sum(session.actual_seconds for session in sessions if session.is_study)


def today_total_seconds(sessions: list[StudySession]) -> int:
    today = datetime.now().date()
    return study_total_seconds([s for s in sessions if datetime.fromtimestamp(s.started_at).date() == today])


def weekly_day_totals(sessions: list[StudySession], now: datetime | None = None) -> list[int]:
    current = now or datetime.now()
    start = current.date() - timedelta(days=current.weekday())
    totals = [0] * 7
    for session in sessions:
        date = datetime.fromtimestamp(session.started_at).date()
        offset = (date - start).days
        if session.is_study and 0 <= offset < 7:
            totals[offset] += session.actual_seconds
    return totals


def natural_week_start(now: datetime | None = None) -> datetime:
    current = now or datetime.now()
    return (current - timedelta(days=current.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
