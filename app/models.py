from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


TimerMode = Literal["stopwatch", "countdown"]
TimerStatus = Literal["running", "paused"]


@dataclass(frozen=True)
class Project:
    id: str
    name: str
    color: str
    is_archived: bool
    created_at: float


@dataclass(frozen=True)
class StudySession:
    id: str
    project_id: str
    project_name: str
    mode: TimerMode
    planned_seconds: int | None
    actual_seconds: int
    started_at: float
    ended_at: float
    completed: bool


@dataclass
class ActiveTimer:
    project_id: str
    mode: TimerMode
    started_at: float
    session_started_at: float
    target_end_at: float | None
    elapsed_before_pause: float
    status: TimerStatus
    saved_at: float
