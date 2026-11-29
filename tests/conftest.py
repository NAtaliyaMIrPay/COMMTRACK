from __future__ import annotations

import pytest

from commtrack.config import Config
from commtrack.db import Database
from commtrack.services import CommTrack


@pytest.fixture
def service(tmp_path):
    db = Database(tmp_path / "commtrack.db")
    return CommTrack(db, Config(default_currency="RUB", due_soon_days=3))


@pytest.fixture
def client(service):
    return service.add_client(
        "Alice",
        contacts=[
            {"platform": "telegram", "handle": "alice", "is_primary": True},
            {"platform": "discord", "handle": "123456789"},
        ],
    )
