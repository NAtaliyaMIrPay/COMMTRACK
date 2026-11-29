from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from commtrack.config import backups_dir, data_dir, default_db_path
from commtrack.i18n import tr

SCHEMA_VERSION = 2

SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    archived INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS client_contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    platform TEXT NOT NULL CHECK(platform IN ('telegram', 'discord')),
    handle TEXT NOT NULL,
    url TEXT,
    is_primary INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_contacts_client ON client_contacts(client_id);

CREATE TABLE IF NOT EXISTS ych_projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    base_price_minor INTEGER NOT NULL DEFAULT 0,
    currency TEXT NOT NULL,
    slots_total INTEGER NOT NULL DEFAULT 0,
    deadline_date TEXT,
    deadline_time TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'closed', 'archived')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL CHECK(kind IN ('commission', 'ych')),
    title TEXT NOT NULL,
    client_id INTEGER REFERENCES clients(id) ON DELETE SET NULL,
    ych_project_id INTEGER REFERENCES ych_projects(id) ON DELETE CASCADE,
    slot_number INTEGER,
    status TEXT NOT NULL,
    deadline_date TEXT,
    deadline_time TEXT,
    start_date TEXT,
    price_minor INTEGER NOT NULL DEFAULT 0,
    currency TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    params_json TEXT NOT NULL DEFAULT '{}',
    notes TEXT NOT NULL DEFAULT '',
    archived INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT,
    delivered_at TEXT,
    CHECK (
        (kind = 'commission' AND ych_project_id IS NULL AND slot_number IS NULL)
        OR
        (kind = 'ych' AND ych_project_id IS NOT NULL AND slot_number IS NOT NULL)
    )
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_ych_slot_unique
    ON orders(ych_project_id, slot_number) WHERE kind = 'ych';
CREATE INDEX IF NOT EXISTS idx_orders_deadline ON orders(deadline_date);
CREATE INDEX IF NOT EXISTS idx_orders_client ON orders(client_id);
CREATE INDEX IF NOT EXISTS idx_orders_project ON orders(ych_project_id);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    amount_minor INTEGER NOT NULL,
    currency TEXT NOT NULL,
    paid_at TEXT NOT NULL,
    method TEXT NOT NULL DEFAULT 'other',
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_payments_order ON payments(order_id);
CREATE INDEX IF NOT EXISTS idx_payments_paid_at ON payments(paid_at);
"""

MIGRATION_V2: tuple[str, ...] = (
    "ALTER TABLE orders ADD COLUMN deadline_days INTEGER",
    """
    UPDATE orders
       SET deadline_date = (
               SELECT p.deadline_date FROM ych_projects p WHERE p.id = orders.ych_project_id
           ),
           deadline_time = (
               SELECT p.deadline_time FROM ych_projects p WHERE p.id = orders.ych_project_id
           )
     WHERE kind = 'ych'
       AND status != 'open'
       AND deadline_date IS NULL
       AND ych_project_id IS NOT NULL
       AND EXISTS (
               SELECT 1 FROM ych_projects p
                WHERE p.id = orders.ych_project_id AND p.deadline_date IS NOT NULL
           )
    """,
    "ALTER TABLE ych_projects DROP COLUMN deadline_date",
    "ALTER TABLE ych_projects DROP COLUMN deadline_time",
)


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Database:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path).expanduser() if path else default_db_path()

    @property
    def exists(self) -> bool:
        return self.path.exists()

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        had_existing_data = self.path.exists() and self.path.stat().st_size > 0
        if self.path.parent == data_dir():
            try:
                self.path.parent.chmod(0o700)
            except OSError:
                pass
        with self.connection() as conn:
            version = int(conn.execute("PRAGMA user_version").fetchone()[0])
            if version > SCHEMA_VERSION:
                raise RuntimeError(
                    tr(
                        "The database was created by a newer COMMTRACK version (schema {version}).",
                        version=version,
                    )
                )
            if version < 1:
                conn.executescript(SCHEMA_V1)
                version = 1
            if version < 2:
                if had_existing_data:
                    backup_dir = self.path.parent / "backups"
                    backup_dir.mkdir(parents=True, exist_ok=True)
                    backup_path = (
                        backup_dir / f"{self.path.stem}-pre-v2-{datetime.now():%Y%m%d-%H%M%S}.db"
                    )
                    with sqlite3.connect(backup_path) as backup:
                        conn.backup(backup)
                    try:
                        backup_path.chmod(0o600)
                    except OSError:
                        pass
                for statement in MIGRATION_V2:
                    conn.execute(statement)
                version = 2
            conn.execute(f"PRAGMA user_version = {version}")
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA busy_timeout = 5000")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def backup(self, destination: str | Path) -> Path:
        destination = Path(destination).expanduser()
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.parent == backups_dir():
            try:
                destination.parent.chmod(0o700)
            except OSError:
                pass
        with self.connection() as source, sqlite3.connect(destination) as target:
            source.backup(target)
        try:
            destination.chmod(0o600)
        except OSError:
            pass
        return destination
