"""Runtime paths shared by source and frozen FocusFlow builds."""

from __future__ import annotations

import sys
from pathlib import Path


PORTABLE_MARKER = "FocusFlow.portable"


def application_root() -> Path:
    """Return the directory users launch FocusFlow from."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_path(relative_path: str | Path) -> Path:
    """Locate an application asset in source and PyInstaller environments."""
    bundle_root = Path(getattr(sys, "_MEIPASS", application_root()))
    return bundle_root / relative_path


def is_portable(root: Path | None = None) -> bool:
    return (root or application_root()).joinpath(PORTABLE_MARKER).is_file()
