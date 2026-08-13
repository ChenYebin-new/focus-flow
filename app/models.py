from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


TimerStage = Literal[
    "study_stopwatch", "study_countdown", "pomodoro_focus", "short_break", "long_break"
]
TimerStatus = Literal["running", "paused"]

STUDY_STAGES = {"study_stopwatch", "study_countdown", "pomodoro_focus"}
BREAK_STAGES = {"short_break", "long_break"}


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
    stage: TimerStage
    planned_seconds: int | None
    actual_seconds: int
    started_at: float
    ended_at: float
    completed: bool
    pomodoro_round: int | None = None

    @property
    def is_study(self) -> bool:
        return self.stage in STUDY_STAGES

    @property
    def mode(self) -> str:
        return "countdown" if self.stage == "study_countdown" else "stopwatch"


@dataclass
class ActiveTimer:
    project_id: str
    stage: TimerStage
    started_at: float
    session_started_at: float
    target_end_at: float | None
    elapsed_before_pause: float
    status: TimerStatus
    saved_at: float
    pomodoro_round: int | None = None

    @property
    def mode(self) -> str:
        return "countdown" if self.stage != "study_stopwatch" else "stopwatch"
