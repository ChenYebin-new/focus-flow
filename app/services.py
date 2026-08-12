from __future__ import annotations

import time
import uuid
from datetime import datetime
from typing import Callable

from .database import Database
from .models import ActiveTimer, Project, StudySession, TimerMode


class ProjectService:
    COLORS = ("#5B7CFA", "#26A69A", "#EC8B5E", "#9B72CF", "#D46A95")

    def __init__(self, database: Database, now: Callable[[], float] = time.time) -> None:
        self.database, self.now = database, now

    def create(self, raw_name: str) -> Project:
        name = raw_name.strip()
        if not name:
            raise ValueError("项目名称不能为空。")
        if len(name) > 40:
            raise ValueError("项目名称不能超过 40 个字符。")
        color = self.COLORS[len(self.database.list_projects(include_archived=True)) % len(self.COLORS)]
        project = Project(str(uuid.uuid4()), name, color, False, self.now())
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


class TimerService:
    def __init__(self, database: Database, now: Callable[[], float] = time.time,
                 monotonic: Callable[[], float] = time.monotonic) -> None:
        self.database, self.now, self.monotonic = database, now, monotonic
        self.active = database.load_active()
        self._monotonic_anchor = monotonic() if self.active and self.active.status == "running" else None

    def start(self, project_id: str, mode: TimerMode, duration_seconds: int | None = None) -> ActiveTimer:
        if self.active:
            raise RuntimeError("已有正在进行的计时。")
        if mode == "countdown" and (duration_seconds is None or duration_seconds <= 0):
            raise ValueError("倒计时需要大于零的时长。")
        current = self.now()
        self.active = ActiveTimer(project_id, mode, current, current,
                                  current + duration_seconds if duration_seconds else None,
                                  0, "running", current)
        self._monotonic_anchor = self.monotonic()
        self._save()
        return self.active

    def elapsed_seconds(self) -> int:
        if not self.active:
            return 0
        if self.active.status == "paused":
            return int(self.active.elapsed_before_pause)
        if self._monotonic_anchor is not None:
            return max(0, int(self.active.elapsed_before_pause + self.monotonic() - self._monotonic_anchor))
        return max(0, int(self.active.elapsed_before_pause + self.now() - self.active.started_at))

    def remaining_seconds(self) -> int:
        if not self.active or self.active.mode != "countdown" or self.active.target_end_at is None:
            return 0
        if self.active.status == "paused":
            return max(0, int(self.active.target_end_at - self.active.saved_at))
        if self._monotonic_anchor is not None:
            initial_remaining = self.active.target_end_at - self.active.started_at
            return max(0, int(initial_remaining - (self.monotonic() - self._monotonic_anchor)))
        return max(0, int(self.active.target_end_at - self.now()))

    def pause(self) -> ActiveTimer:
        if not self.active or self.active.status != "running":
            raise RuntimeError("当前没有可暂停的计时。")
        current = self.now()
        elapsed = self.elapsed_seconds()
        if self.active.mode == "countdown" and self.remaining_seconds() <= 0:
            self.finish(completed=True)
            raise RuntimeError("倒计时已结束。")
        self.active.elapsed_before_pause = elapsed
        self.active.status = "paused"
        self.active.saved_at = current
        self._monotonic_anchor = None
        self._save()
        return self.active

    def resume(self) -> ActiveTimer:
        if not self.active or self.active.status != "paused":
            raise RuntimeError("当前没有已暂停的计时。")
        current = self.now()
        if self.active.mode == "countdown":
            remaining = self.remaining_seconds()
            self.active.target_end_at = current + remaining
        self.active.started_at = current
        self.active.status = "running"
        self.active.saved_at = current
        self._monotonic_anchor = self.monotonic()
        self._save()
        return self.active

    def poll(self) -> StudySession | None:
        if self.active and self.active.mode == "countdown" and self.active.status == "running" and self.remaining_seconds() <= 0:
            return self.finish(completed=True)
        return None

    def finish(self, completed: bool = False, at: float | None = None) -> StudySession | None:
        if not self.active:
            return None
        current = at if at is not None else self.now()
        elapsed = self.elapsed_seconds()
        planned = None
        if self.active.mode == "countdown" and self.active.target_end_at is not None:
            planned = elapsed + self.remaining_seconds()
            if completed:
                elapsed = planned
        session = StudySession(str(uuid.uuid4()), self.active.project_id, "", self.active.mode,
                               planned, max(0, elapsed), self.active.session_started_at,
                               current, completed)
        project = self.database.get_project(session.project_id)
        if not project:
            raise RuntimeError("计时项目不存在。")
        session = StudySession(**{**session.__dict__, "project_name": project.name})
        self.database.add_session(session)
        self.active = None
        self._monotonic_anchor = None
        self.database.clear_active()
        return session

    def discard(self) -> None:
        self.active = None
        self._monotonic_anchor = None
        self.database.clear_active()

    def resume_after_restart(self) -> StudySession | None:
        if not self.active:
            return None
        if self.active.status == "running" and self.active.mode == "countdown" and self.active.target_end_at and self.now() >= self.active.target_end_at:
            return self.finish(completed=True)
        if self.active.status == "running":
            self.active.elapsed_before_pause += max(0, self.now() - self.active.saved_at)
            self.active.started_at = self.now()
            self.active.saved_at = self.now()
        self._monotonic_anchor = self.monotonic()
        self._save()
        return None

    def finish_at_last_save(self) -> StudySession | None:
        if not self.active:
            return None
        if self.active.status == "running":
            # Preserve only the duration known at the last durable checkpoint.
            elapsed = self.active.elapsed_before_pause + max(0, self.active.saved_at - self.active.started_at)
            self.active.elapsed_before_pause = elapsed
            self.active.status = "paused"
        return self.finish(completed=False, at=self.active.saved_at)

    def persist(self) -> None:
        """Save the active state before a normal application shutdown."""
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
    seconds = max(0, int(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def today_total_seconds(sessions: list[StudySession]) -> int:
    today = datetime.now().date()
    return sum(s.actual_seconds for s in sessions if datetime.fromtimestamp(s.started_at).date() == today)
