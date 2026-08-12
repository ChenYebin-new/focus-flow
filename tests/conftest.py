from __future__ import annotations

import pytest

from app.database import Database


@pytest.fixture
def database(tmp_path):
    db = Database(tmp_path / "test.db")
    yield db
    db.close()
