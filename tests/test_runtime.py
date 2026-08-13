from __future__ import annotations

from app.database import default_database_path
from app.runtime import PORTABLE_MARKER, is_portable
from app.version import __version__


def test_version_is_a_release_version():
    assert __version__ == "1.2.0"


def test_portable_database_is_stored_beside_the_application(tmp_path):
    (tmp_path / PORTABLE_MARKER).touch()
    path = default_database_path(tmp_path)
    assert path == tmp_path / "data" / "focusflow.db"
    assert path.parent.is_dir()


def test_non_portable_directory_uses_the_normal_data_policy(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    assert not is_portable(tmp_path)
    assert default_database_path(tmp_path) == tmp_path / "appdata" / "FocusFlow" / "focusflow.db"
