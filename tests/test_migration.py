from __future__ import annotations

import sqlite3

from commtrack.db import SCHEMA_V1, Database


def test_v1_to_v2_deadline_migration(tmp_path):
    path = tmp_path / "old.db"
    now = "2026-01-01T00:00:00"
    with sqlite3.connect(path) as conn:
        conn.executescript(SCHEMA_V1)
        conn.execute("PRAGMA user_version = 1")
        conn.execute(
            "INSERT INTO ych_projects"
            "(title, currency, slots_total, deadline_date, deadline_time, status, "
            " created_at, updated_at) "
            "VALUES ('Old YCH', 'RUB', 2, '2026-02-01', '18:00', 'open', ?, ?)",
            (now, now),
        )
        conn.execute(
            "INSERT INTO orders"
            "(kind, title, ych_project_id, slot_number, status, price_minor, currency, "
            " created_at, updated_at) "
            "VALUES ('ych', 'open slot', 1, 1, 'open', 1000, 'RUB', ?, ?)",
            (now, now),
        )
        conn.execute(
            "INSERT INTO orders"
            "(kind, title, ych_project_id, slot_number, status, price_minor, currency, "
            " created_at, updated_at) "
            "VALUES ('ych', 'reserved slot', 1, 2, 'reserved', 1000, 'RUB', ?, ?)",
            (now, now),
        )
        conn.commit()

    db = Database(path)
    db.initialize()

    with db.connection() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
        project_columns = {row["name"] for row in conn.execute("PRAGMA table_info(ych_projects)")}
        assert "deadline_date" not in project_columns
        assert "deadline_time" not in project_columns
        order_columns = {row["name"] for row in conn.execute("PRAGMA table_info(orders)")}
        assert "deadline_days" in order_columns
        rows = conn.execute(
            "SELECT slot_number, deadline_date, deadline_time, deadline_days "
            "FROM orders ORDER BY slot_number"
        ).fetchall()
    assert tuple(rows[0]) == (1, None, None, None)
    assert tuple(rows[1]) == (2, "2026-02-01", "18:00", None)
    assert (tmp_path / "backups").exists()
    assert list((tmp_path / "backups").glob("old-pre-v2-*.db"))


def test_fresh_database_has_v2_schema(tmp_path):
    db = Database(tmp_path / "fresh.db")
    db.initialize()
    with db.connection() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
        project_columns = {row["name"] for row in conn.execute("PRAGMA table_info(ych_projects)")}
        order_columns = {row["name"] for row in conn.execute("PRAGMA table_info(orders)")}
    assert "deadline_date" not in project_columns
    assert "deadline_time" not in project_columns
    assert "deadline_days" in order_columns
