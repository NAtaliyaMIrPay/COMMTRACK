from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from commtrack.config import Config, backups_dir, normalize_currency
from commtrack.db import Database, now_iso
from commtrack.i18n import tr
from commtrack.models import (
    COMMISSION_STATUSES,
    PAYMENT_METHODS,
    PROJECT_STATUSES,
    YCH_SLOT_STATUSES,
    Client,
    Contact,
    Dashboard,
    EarningsReport,
    EarningsRow,
    MoneyTotals,
    Order,
    Payment,
    YchProject,
    client_to_dict,
    order_to_dict,
    project_to_dict,
)
from commtrack.validation import (
    ValidationError,
    compute_deadline_from_created,
    current_month,
    format_money_plain,
    normalize_params,
    parse_date,
    parse_month,
    parse_payment_date,
    validate_contact,
    validate_deadline_days,
    validate_status,
)

UNSET = object()

ORDER_SELECT = """
SELECT o.*,
       c.name AS client_name,
       p.title AS project_title,
       COALESCE((SELECT SUM(pay.amount_minor) FROM payments pay WHERE pay.order_id = o.id), 0)
           AS paid_minor
FROM orders o
LEFT JOIN clients c ON c.id = o.client_id
LEFT JOIN ych_projects p ON p.id = o.ych_project_id
"""

PROJECT_SELECT = """
SELECT p.*,
       (SELECT COUNT(*) FROM orders o
          WHERE o.ych_project_id = p.id AND o.archived = 0) AS slots_created,
       (SELECT COALESCE(SUM(o.price_minor), 0) FROM orders o
          WHERE o.ych_project_id = p.id AND o.archived = 0 AND o.status != 'cancelled')
           AS expected_minor,
       (SELECT COALESCE(SUM(pay.amount_minor), 0)
          FROM payments pay JOIN orders o ON o.id = pay.order_id
          WHERE o.ych_project_id = p.id AND o.archived = 0 AND o.status != 'cancelled')
           AS paid_minor,
       (SELECT COUNT(*) FROM orders o
          WHERE o.ych_project_id = p.id AND o.archived = 0 AND o.status = 'open') AS slots_open,
       (SELECT COUNT(*) FROM orders o
          WHERE o.ych_project_id = p.id AND o.archived = 0
            AND o.status NOT IN ('open', 'done', 'delivered', 'cancelled')) AS slots_active
FROM ych_projects p
"""


class NotFoundError(LookupError):
    pass


def _like(value: str) -> str:
    return f"%{value.strip()}%"


def _as_bool(value: Any) -> bool:
    return bool(value)


def _parse_params_json(raw: str | None) -> dict[str, str]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(key): str(value) for key, value in data.items()}


def _row_to_contact(row: Any) -> Contact:
    return Contact(
        id=int(row["id"]),
        client_id=int(row["client_id"]),
        platform=str(row["platform"]),
        handle=str(row["handle"]),
        url=row["url"],
        is_primary=_as_bool(row["is_primary"]),
        note=str(row["note"] or ""),
        created_at=str(row["created_at"] or ""),
    )


def _row_to_client(row: Any, contacts: list[Contact] | None = None) -> Client:
    return Client(
        id=int(row["id"]),
        name=str(row["name"]),
        notes=str(row["notes"] or ""),
        archived=_as_bool(row["archived"]),
        created_at=str(row["created_at"] or ""),
        updated_at=str(row["updated_at"] or ""),
        contacts=contacts or [],
    )


def _row_to_order(row: Any) -> Order:
    return Order(
        id=int(row["id"]),
        kind=str(row["kind"]),
        title=str(row["title"]),
        status=str(row["status"]),
        currency=str(row["currency"]),
        price_minor=int(row["price_minor"] or 0),
        client_id=row["client_id"],
        ych_project_id=row["ych_project_id"],
        slot_number=row["slot_number"],
        deadline_date=row["deadline_date"],
        deadline_time=row["deadline_time"],
        deadline_days=row["deadline_days"],
        start_date=row["start_date"],
        description=str(row["description"] or ""),
        params=_parse_params_json(row["params_json"]),
        notes=str(row["notes"] or ""),
        archived=_as_bool(row["archived"]),
        created_at=str(row["created_at"] or ""),
        updated_at=str(row["updated_at"] or ""),
        completed_at=row["completed_at"],
        delivered_at=row["delivered_at"],
        client_name=row["client_name"],
        project_title=row["project_title"],
        paid_minor=int(row["paid_minor"] or 0),
    )


def _row_to_payment(row: Any) -> Payment:
    return Payment(
        id=int(row["id"]),
        order_id=int(row["order_id"]),
        amount_minor=int(row["amount_minor"]),
        currency=str(row["currency"]),
        paid_at=str(row["paid_at"]),
        method=str(row["method"] or "other"),
        note=str(row["note"] or ""),
        created_at=str(row["created_at"] or ""),
    )


def _row_to_project(row: Any) -> YchProject:
    return YchProject(
        id=int(row["id"]),
        title=str(row["title"]),
        currency=str(row["currency"]),
        base_price_minor=int(row["base_price_minor"] or 0),
        description=str(row["description"] or ""),
        slots_total=int(row["slots_total"] or 0),
        status=str(row["status"]),
        created_at=str(row["created_at"] or ""),
        updated_at=str(row["updated_at"] or ""),
        slots_created=int(row["slots_created"] or 0),
        expected_minor=int(row["expected_minor"] or 0),
        paid_minor=int(row["paid_minor"] or 0),
        slots_open=int(row["slots_open"] or 0),
        slots_active=int(row["slots_active"] or 0),
    )


class CommTrack:
    def __init__(self, db: Database | None = None, config: Config | None = None) -> None:
        self.db = db or Database()
        self.config = config or Config.load()
        self.db.initialize()

    # ------------------------------------------------------------------ clients

    def add_client(
        self,
        name: str,
        notes: str = "",
        contacts: list[dict[str, Any]] | None = None,
    ) -> Client:
        name = name.strip()
        if not name:
            raise ValidationError(tr("Client name cannot be empty."))
        now = now_iso()
        with self.db.connection() as conn:
            cursor = conn.execute(
                "INSERT INTO clients(name, notes, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (name, notes.strip(), now, now),
            )
            client_id = int(cursor.lastrowid)
            for contact in contacts or []:
                self._insert_contact(
                    conn,
                    client_id,
                    platform=str(contact.get("platform", "")),
                    handle=str(contact.get("handle", "")),
                    url=contact.get("url"),
                    is_primary=bool(contact.get("is_primary", False)),
                    note=str(contact.get("note", "")),
                )
        return self.get_client(client_id)

    def update_client(
        self,
        client_id: int,
        *,
        name: str | None = None,
        notes: str | None = None,
        archived: bool | None = None,
    ) -> Client:
        self.get_client(client_id)
        fields: dict[str, Any] = {}
        if name is not None:
            name = name.strip()
            if not name:
                raise ValidationError(tr("Client name cannot be empty."))
            fields["name"] = name
        if notes is not None:
            fields["notes"] = notes.strip()
        if archived is not None:
            fields["archived"] = int(archived)
        if fields:
            fields["updated_at"] = now_iso()
            assignments = ", ".join(f"{key} = ?" for key in fields)
            with self.db.connection() as conn:
                conn.execute(
                    f"UPDATE clients SET {assignments} WHERE id = ?",
                    (*fields.values(), client_id),
                )
        return self.get_client(client_id)

    def get_client(self, client_id: int) -> Client:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
            if not row:
                raise NotFoundError(tr("Client #{id} not found.", id=client_id))
            contacts = conn.execute(
                "SELECT * FROM client_contacts WHERE client_id = ? ORDER BY is_primary DESC, id",
                (client_id,),
            ).fetchall()
        return _row_to_client(row, [_row_to_contact(contact) for contact in contacts])

    def list_clients(
        self, include_archived: bool = False, search: str | None = None
    ) -> list[Client]:
        query = "SELECT * FROM clients"
        conditions: list[str] = []
        params: list[Any] = []
        if not include_archived:
            conditions.append("archived = 0")
        if search:
            conditions.append("name LIKE ?")
            params.append(_like(search))
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY archived, name COLLATE NOCASE"
        with self.db.connection() as conn:
            rows = conn.execute(query, params).fetchall()
            if not rows:
                return []
            ids = [int(row["id"]) for row in rows]
            placeholders = ",".join("?" for _ in ids)
            contact_rows = conn.execute(
                f"SELECT * FROM client_contacts WHERE client_id IN ({placeholders}) "
                "ORDER BY is_primary DESC, id",
                ids,
            ).fetchall()
        contacts_by_client: dict[int, list[Contact]] = defaultdict(list)
        for contact_row in contact_rows:
            contacts_by_client[int(contact_row["client_id"])].append(_row_to_contact(contact_row))
        return [_row_to_client(row, contacts_by_client[int(row["id"])]) for row in rows]

    def resolve_client(self, value: str | int) -> Client:
        if isinstance(value, int) or str(value).strip().isdigit():
            return self.get_client(int(value))
        needle = str(value).strip().lower()
        clients = self.list_clients(include_archived=True)
        exact = [client for client in clients if client.name.lower() == needle]
        if len(exact) == 1:
            return exact[0]
        matches = [client for client in clients if needle in client.name.lower()]
        if len(matches) == 1:
            return matches[0]
        if not matches:
            raise NotFoundError(tr("Client {value!r} not found.", value=value))
        raise ValidationError(
            tr(
                "Multiple clients found: {clients}. Specify an ID.",
                clients=", ".join(f"#{client.id} {client.name}" for client in matches),
            )
        )

    def add_contact(
        self,
        client_id: int,
        platform: str,
        handle: str,
        url: str | None = None,
        is_primary: bool = False,
        note: str = "",
    ) -> Contact:
        self.get_client(client_id)
        with self.db.connection() as conn:
            contact_id = self._insert_contact(
                conn, client_id, platform, handle, url, is_primary, note
            )
            row = conn.execute(
                "SELECT * FROM client_contacts WHERE id = ?", (contact_id,)
            ).fetchone()
        return _row_to_contact(row)

    def _insert_contact(
        self,
        conn: Any,
        client_id: int,
        platform: str,
        handle: str,
        url: str | None = None,
        is_primary: bool = False,
        note: str = "",
    ) -> int:
        platform = platform.strip().lower()
        handle, url = validate_contact(platform, handle, url)
        count = int(
            conn.execute(
                "SELECT COUNT(*) FROM client_contacts WHERE client_id = ?", (client_id,)
            ).fetchone()[0]
        )
        if count == 0:
            is_primary = True
        if is_primary:
            conn.execute(
                "UPDATE client_contacts SET is_primary = 0 WHERE client_id = ?", (client_id,)
            )
        cursor = conn.execute(
            "INSERT INTO client_contacts"
            "(client_id, platform, handle, url, is_primary, note, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (client_id, platform, handle, url, int(is_primary), note.strip(), now_iso()),
        )
        return int(cursor.lastrowid)

    def update_contact(
        self,
        contact_id: int,
        *,
        platform: str | None = None,
        handle: str | None = None,
        url: str | None = None,
        is_primary: bool | None = None,
        note: str | None = None,
    ) -> Contact:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM client_contacts WHERE id = ?", (contact_id,)
            ).fetchone()
            if not row:
                raise NotFoundError(tr("Contact #{id} not found.", id=contact_id))
            new_platform = platform.strip().lower() if platform else str(row["platform"])
            new_handle = handle if handle is not None else str(row["handle"])
            platform_changed = new_platform != str(row["platform"])
            handle_changed = new_handle != str(row["handle"])
            if url is not None:
                new_url = url
            elif platform_changed or handle_changed:
                new_url = None
            else:
                new_url = row["url"]
            new_handle, new_url = validate_contact(new_platform, new_handle, new_url)
            fields: dict[str, Any] = {
                "platform": new_platform,
                "handle": new_handle,
                "url": new_url,
            }
            if is_primary is not None:
                fields["is_primary"] = int(is_primary)
                if is_primary:
                    conn.execute(
                        "UPDATE client_contacts SET is_primary = 0 WHERE client_id = ?",
                        (row["client_id"],),
                    )
            if note is not None:
                fields["note"] = note.strip()
            assignments = ", ".join(f"{key} = ?" for key in fields)
            conn.execute(
                f"UPDATE client_contacts SET {assignments} WHERE id = ?",
                (*fields.values(), contact_id),
            )
            updated = conn.execute(
                "SELECT * FROM client_contacts WHERE id = ?", (contact_id,)
            ).fetchone()
        return _row_to_contact(updated)

    def remove_contact(self, contact_id: int) -> None:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM client_contacts WHERE id = ?", (contact_id,)
            ).fetchone()
            if not row:
                raise NotFoundError(tr("Contact #{id} not found.", id=contact_id))
            conn.execute("DELETE FROM client_contacts WHERE id = ?", (contact_id,))
            if row["is_primary"]:
                next_row = conn.execute(
                    "SELECT id FROM client_contacts WHERE client_id = ? ORDER BY id LIMIT 1",
                    (row["client_id"],),
                ).fetchone()
                if next_row:
                    conn.execute(
                        "UPDATE client_contacts SET is_primary = 1 WHERE id = ?",
                        (next_row["id"],),
                    )

    # --------------------------------------------------------------- YCH projects

    def add_ych_project(
        self,
        title: str,
        *,
        base_price_minor: int = 0,
        currency: str | None = None,
        slots_total: int = 0,
        description: str = "",
        status: str = "open",
        auto_create_slots: bool = False,
    ) -> YchProject:
        title = title.strip()
        if not title:
            raise ValidationError(tr("YCH project title cannot be empty."))
        currency = normalize_currency(currency or self.config.default_currency)
        if base_price_minor < 0:
            raise ValidationError(tr("Price cannot be negative."))
        if slots_total < 0:
            raise ValidationError(tr("The number of slots cannot be negative."))
        if status not in PROJECT_STATUSES:
            raise ValidationError(tr("Invalid YCH project status."))
        now = now_iso()
        with self.db.connection() as conn:
            cursor = conn.execute(
                "INSERT INTO ych_projects"
                "(title, description, base_price_minor, currency, slots_total, "
                " status, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    title,
                    description.strip(),
                    base_price_minor,
                    currency,
                    slots_total,
                    status,
                    now,
                    now,
                ),
            )
            project_id = int(cursor.lastrowid)
            if auto_create_slots:
                for number in range(1, slots_total + 1):
                    self._insert_ych_slot_conn(
                        conn,
                        project_id=project_id,
                        project_title=title,
                        project_currency=currency,
                        project_price=base_price_minor,
                        slot_number=number,
                        title=tr("{title} — slot {number}", title=title, number=number),
                    )
        return self.get_ych_project(project_id)

    def update_ych_project(
        self,
        project_id: int,
        *,
        title: str | None = None,
        base_price_minor: int | None = None,
        currency: str | None = None,
        slots_total: int | None = None,
        description: str | None = None,
        status: str | None = None,
    ) -> YchProject:
        current = self.get_ych_project(project_id)
        fields: dict[str, Any] = {}
        if title is not None:
            title = title.strip()
            if not title:
                raise ValidationError(tr("YCH project title cannot be empty."))
            fields["title"] = title
        if base_price_minor is not None:
            if base_price_minor < 0:
                raise ValidationError(tr("Price cannot be negative."))
            fields["base_price_minor"] = base_price_minor
        if currency is not None:
            currency = normalize_currency(currency)
            if current.slots_created and currency != current.currency:
                raise ValidationError(tr("Cannot change the project currency while it has slots."))
            fields["currency"] = currency
        if slots_total is not None:
            if slots_total < 0:
                raise ValidationError(tr("The number of slots cannot be negative."))
            fields["slots_total"] = slots_total
        if description is not None:
            fields["description"] = description.strip()
        if status is not None:
            if status not in PROJECT_STATUSES:
                raise ValidationError(tr("Invalid YCH project status."))
            fields["status"] = status
        if fields:
            fields["updated_at"] = now_iso()
            assignments = ", ".join(f"{key} = ?" for key in fields)
            with self.db.connection() as conn:
                conn.execute(
                    f"UPDATE ych_projects SET {assignments} WHERE id = ?",
                    (*fields.values(), project_id),
                )
        return self.get_ych_project(project_id)

    def get_ych_project(self, project_id: int, with_slots: bool = False) -> YchProject:
        with self.db.connection() as conn:
            row = conn.execute(f"{PROJECT_SELECT} WHERE p.id = ?", (project_id,)).fetchone()
        if not row:
            raise NotFoundError(tr("YCH project #{id} not found.", id=project_id))
        return _row_to_project(row)

    def list_ych_projects(
        self, include_archived: bool = False, search: str | None = None
    ) -> list[YchProject]:
        query = PROJECT_SELECT
        conditions: list[str] = []
        params: list[Any] = []
        if not include_archived:
            conditions.append("p.status != 'archived'")
        if search:
            conditions.append("(p.title LIKE ? OR p.description LIKE ?)")
            params.extend([_like(search), _like(search)])
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY p.status = 'archived', p.created_at DESC, p.id DESC"
        with self.db.connection() as conn:
            rows = conn.execute(query, params).fetchall()
        return [_row_to_project(row) for row in rows]

    def list_ych_slots(self, project_id: int, include_archived: bool = False) -> list[Order]:
        return self.list_orders(
            kind="ych", project_id=project_id, include_archived=include_archived
        )

    def archive_ych_project(self, project_id: int) -> YchProject:
        self.get_ych_project(project_id)
        with self.db.connection() as conn:
            conn.execute(
                "UPDATE ych_projects SET status = 'archived', updated_at = ? WHERE id = ?",
                (now_iso(), project_id),
            )
        return self.get_ych_project(project_id)

    # -------------------------------------------------------------------- orders

    def add_commission(
        self,
        title: str,
        *,
        client_id: int | None = None,
        price_minor: int = 0,
        currency: str | None = None,
        deadline_date: str | None = None,
        deadline_time: str | None = None,
        deadline_days: int | None = None,
        status: str = "inquiry",
        description: str = "",
        params: dict[str, str] | None = None,
        notes: str = "",
        start_date: str | None = None,
    ) -> Order:
        title = title.strip()
        if not title:
            raise ValidationError(tr("Order title cannot be empty."))
        status = validate_status("commission", status)
        if price_minor < 0:
            raise ValidationError(tr("Price cannot be negative."))
        currency = normalize_currency(currency or self.config.default_currency)
        if client_id is not None:
            self.get_client(client_id)
        now = now_iso()
        if deadline_days is not None:
            if deadline_date is not None:
                raise ValidationError(tr("Choose either a term or an exact date, not both."))
            deadline_days = validate_deadline_days(deadline_days)
            deadline_date, deadline_time = compute_deadline_from_created(
                now, deadline_days, deadline_time
            )
        else:
            deadline_date, deadline_time = self._validated_deadline(deadline_date, deadline_time)
        completed_at = now if status in {"done", "delivered"} else None
        delivered_at = now if status == "delivered" else None
        with self.db.connection() as conn:
            cursor = conn.execute(
                "INSERT INTO orders"
                "(kind, title, client_id, status, deadline_date, deadline_time, "
                " deadline_days, start_date, price_minor, currency, description, "
                " params_json, notes, created_at, updated_at, completed_at, delivered_at) "
                "VALUES ('commission', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    title,
                    client_id,
                    status,
                    deadline_date,
                    deadline_time,
                    deadline_days,
                    start_date,
                    price_minor,
                    currency,
                    description.strip(),
                    json.dumps(normalize_params(params), ensure_ascii=False),
                    notes.strip(),
                    now,
                    now,
                    completed_at,
                    delivered_at,
                ),
            )
            order_id = int(cursor.lastrowid)
        return self.get_order(order_id)

    def add_ych_slot(
        self,
        project_id: int,
        *,
        slot_number: int | None = None,
        client_id: int | None = None,
        title: str | None = None,
        price_minor: int | None = None,
        deadline_date: str | None = None,
        deadline_time: str | None = None,
        deadline_days: int | None = None,
        deadline_explicit: bool = False,
        status: str | None = None,
        description: str = "",
        params: dict[str, str] | None = None,
        notes: str = "",
        start_date: str | None = None,
    ) -> Order:
        project = self.get_ych_project(project_id)
        if client_id is not None:
            self.get_client(client_id)
        status = status or ("reserved" if client_id else "open")
        status = validate_status("ych", status)
        if status != "open" and client_id is None:
            raise ValidationError(tr("A non-open slot must have a client."))
        now = now_iso()
        if status == "open":
            if deadline_days is not None or deadline_date is not None or deadline_time is not None:
                raise ValidationError(tr("An open slot cannot have a deadline."))
            deadline_days = None
            deadline_date = None
            deadline_time = None
        elif deadline_days is not None:
            if deadline_date is not None:
                raise ValidationError(tr("Choose either a term or an exact date, not both."))
            deadline_days = validate_deadline_days(deadline_days)
            deadline_date, deadline_time = compute_deadline_from_created(
                now, deadline_days, deadline_time
            )
        elif deadline_date is not None or deadline_time is not None:
            deadline_date, deadline_time = self._validated_deadline(deadline_date, deadline_time)
            deadline_days = None
        elif deadline_explicit:
            deadline_days = None
            deadline_date = None
            deadline_time = None
        else:
            deadline_days = validate_deadline_days(self.config.default_deadline_days)
            deadline_date, deadline_time = compute_deadline_from_created(now, deadline_days, None)
        with self.db.connection() as conn:
            if slot_number is None:
                row = conn.execute(
                    "SELECT COALESCE(MAX(slot_number), 0) FROM orders WHERE ych_project_id = ?",
                    (project_id,),
                ).fetchone()
                slot_number = int(row[0]) + 1
            if slot_number < 1:
                raise ValidationError(tr("The slot number must be positive."))
            price = project.base_price_minor if price_minor is None else price_minor
            if price < 0:
                raise ValidationError(tr("Price cannot be negative."))
            order_id = self._insert_ych_slot_conn(
                conn,
                project_id=project_id,
                project_title=project.title,
                project_currency=project.currency,
                project_price=price,
                slot_number=slot_number,
                title=title
                or tr("{title} — slot {number}", title=project.title, number=slot_number),
                client_id=client_id,
                status=status,
                deadline_date=deadline_date,
                deadline_time=deadline_time,
                deadline_days=deadline_days,
                description=description,
                params=params,
                notes=notes,
                start_date=start_date,
                created_at=now,
            )
            if slot_number > project.slots_total:
                conn.execute(
                    "UPDATE ych_projects SET slots_total = ?, updated_at = ? WHERE id = ?",
                    (slot_number, now_iso(), project_id),
                )
        return self.get_order(order_id)

    def _insert_ych_slot_conn(
        self,
        conn: Any,
        *,
        project_id: int,
        project_title: str,
        project_currency: str,
        project_price: int,
        slot_number: int,
        title: str,
        client_id: int | None = None,
        status: str = "open",
        deadline_date: str | None = None,
        deadline_time: str | None = None,
        deadline_days: int | None = None,
        description: str = "",
        params: dict[str, str] | None = None,
        notes: str = "",
        start_date: str | None = None,
        created_at: str | None = None,
    ) -> int:
        now = created_at or now_iso()
        completed_at = now if status in {"done", "delivered"} else None
        delivered_at = now if status == "delivered" else None
        try:
            cursor = conn.execute(
                "INSERT INTO orders"
                "(kind, title, client_id, ych_project_id, slot_number, status, "
                " deadline_date, deadline_time, deadline_days, start_date, price_minor, "
                " currency, description, params_json, notes, created_at, updated_at, "
                " completed_at, delivered_at) "
                "VALUES ('ych', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    title.strip()
                    or tr("{title} — slot {number}", title=project_title, number=slot_number),
                    client_id,
                    project_id,
                    slot_number,
                    status,
                    deadline_date,
                    deadline_time,
                    deadline_days,
                    start_date,
                    project_price,
                    project_currency,
                    description.strip(),
                    json.dumps(normalize_params(params), ensure_ascii=False),
                    notes.strip(),
                    now,
                    now,
                    completed_at,
                    delivered_at,
                ),
            )
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc):
                raise ValidationError(
                    tr("Slot #{number} already exists.", number=slot_number)
                ) from exc
            raise
        return int(cursor.lastrowid)

    def update_order(
        self,
        order_id: int,
        *,
        title: str | None = None,
        client_id: Any = UNSET,
        status: str | None = None,
        deadline_date: Any = UNSET,
        deadline_time: Any = UNSET,
        deadline_days: Any = UNSET,
        start_date: Any = UNSET,
        price_minor: int | None = None,
        currency: str | None = None,
        description: str | None = None,
        params: dict[str, str] | None = None,
        notes: str | None = None,
        archived: bool | None = None,
        slot_number: int | None = None,
    ) -> Order:
        current = self.get_order(order_id)
        fields: dict[str, Any] = {}
        new_status = current.status
        if status is not None:
            new_status = validate_status(current.kind, status)
        if title is not None:
            title = title.strip()
            if not title:
                raise ValidationError(tr("Order title cannot be empty."))
            fields["title"] = title
        if client_id is not UNSET:
            if client_id is not None:
                self.get_client(int(client_id))
            fields["client_id"] = client_id
        new_client_id = fields.get("client_id", current.client_id)
        if (
            current.kind == "ych"
            and current.status == "open"
            and status is None
            and client_id is not UNSET
            and client_id is not None
        ):
            new_status = "reserved"
            fields["status"] = "reserved"
        if status is not None:
            fields["status"] = new_status
            if new_status in {"done", "delivered"}:
                if not current.completed_at:
                    fields["completed_at"] = now_iso()
                if new_status == "delivered":
                    if not current.delivered_at:
                        fields["delivered_at"] = now_iso()
                else:
                    fields["delivered_at"] = None
            else:
                fields["completed_at"] = None
                fields["delivered_at"] = None
        deadline_intent = (
            deadline_days is not UNSET or deadline_date is not UNSET or deadline_time is not UNSET
        )
        if new_status == "open":
            if deadline_intent:
                raise ValidationError(tr("An open slot cannot have a deadline."))
            if status is not None:
                fields["deadline_days"] = None
                fields["deadline_date"] = None
                fields["deadline_time"] = None
        else:
            if (
                deadline_days is not UNSET
                and deadline_days is not None
                and deadline_date is not UNSET
                and deadline_date is not None
            ):
                raise ValidationError(tr("Choose either a term or an exact date, not both."))
            if deadline_days is not UNSET and deadline_days is not None:
                days = validate_deadline_days(deadline_days)
                time_value = current.deadline_time if deadline_time is UNSET else deadline_time
                date_value, time_value = compute_deadline_from_created(
                    current.created_at, days, time_value
                )
                fields["deadline_days"] = days
                fields["deadline_date"] = date_value
                fields["deadline_time"] = time_value
            elif deadline_days is not UNSET and deadline_days is None:
                if deadline_date is not UNSET and deadline_date is not None:
                    time_value = current.deadline_time if deadline_time is UNSET else deadline_time
                    date_value, time_value = self._validated_deadline(deadline_date, time_value)
                    fields["deadline_days"] = None
                    fields["deadline_date"] = date_value
                    fields["deadline_time"] = time_value
                else:
                    fields["deadline_days"] = None
                    fields["deadline_date"] = None
                    fields["deadline_time"] = None
            elif deadline_date is not UNSET or deadline_time is not UNSET:
                date_value = current.deadline_date if deadline_date is UNSET else deadline_date
                time_value = current.deadline_time if deadline_time is UNSET else deadline_time
                if date_value in (None, ""):
                    time_value = None
                date_value, time_value = self._validated_deadline(date_value, time_value)
                fields["deadline_days"] = None
                fields["deadline_date"] = date_value
                fields["deadline_time"] = time_value
            elif current.status == "open" and new_status not in {"open", "cancelled"}:
                days = validate_deadline_days(self.config.default_deadline_days)
                date_value, time_value = compute_deadline_from_created(
                    current.created_at, days, None
                )
                fields["deadline_days"] = days
                fields["deadline_date"] = date_value
                fields["deadline_time"] = time_value
        if start_date is not UNSET:
            fields["start_date"] = start_date
        if price_minor is not None:
            if price_minor < 0:
                raise ValidationError(tr("Price cannot be negative."))
            fields["price_minor"] = price_minor
        if currency is not None:
            currency = normalize_currency(currency)
            if currency != current.currency:
                payments = self.list_payments(order_id=order_id)
                if payments:
                    raise ValidationError(
                        tr("Cannot change the currency of an order that already has payments.")
                    )
                if current.kind == "ych" and current.ych_project_id is not None:
                    project = self.get_ych_project(current.ych_project_id)
                    if currency != project.currency:
                        raise ValidationError(
                            tr("The YCH slot currency must match the project currency.")
                        )
            fields["currency"] = currency
        if description is not None:
            fields["description"] = description.strip()
        if params is not None:
            fields["params_json"] = json.dumps(normalize_params(params), ensure_ascii=False)
        if notes is not None:
            fields["notes"] = notes.strip()
        if archived is not None:
            fields["archived"] = int(archived)
        if slot_number is not None:
            if current.kind != "ych":
                raise ValidationError(tr("Only YCH orders have a slot number."))
            if slot_number < 1:
                raise ValidationError(tr("The slot number must be positive."))
            fields["slot_number"] = slot_number
        if current.kind == "ych" and new_status != "open" and new_client_id is None:
            raise ValidationError(tr("A non-open slot must have a client."))
        if fields:
            fields["updated_at"] = now_iso()
            assignments = ", ".join(f"{key} = ?" for key in fields)
            try:
                with self.db.connection() as conn:
                    conn.execute(
                        f"UPDATE orders SET {assignments} WHERE id = ?",
                        (*fields.values(), order_id),
                    )
                    if (
                        current.kind == "ych"
                        and current.ych_project_id is not None
                        and "slot_number" in fields
                    ):
                        conn.execute(
                            "UPDATE ych_projects SET slots_total = MAX(slots_total, ?), "
                            "updated_at = ? WHERE id = ?",
                            (fields["slot_number"], now_iso(), current.ych_project_id),
                        )
            except Exception as exc:
                if "UNIQUE constraint failed" in str(exc):
                    raise ValidationError(tr("A slot with this number already exists.")) from exc
                raise
        return self.get_order(order_id)

    def set_status(self, order_id: int, status: str) -> Order:
        return self.update_order(order_id, status=status)

    def set_deadline(
        self, order_id: int, date_value: str | None, time_value: str | None = None
    ) -> Order:
        return self.update_order(order_id, deadline_date=date_value, deadline_time=time_value)

    def archive_order(self, order_id: int) -> Order:
        return self.update_order(order_id, archived=True)

    def restore_order(self, order_id: int) -> Order:
        return self.update_order(order_id, archived=False)

    def delete_order(self, order_id: int) -> None:
        self.get_order(order_id)
        with self.db.connection() as conn:
            conn.execute("DELETE FROM orders WHERE id = ?", (order_id,))

    def get_order(self, order_id: int) -> Order:
        with self.db.connection() as conn:
            row = conn.execute(f"{ORDER_SELECT} WHERE o.id = ?", (order_id,)).fetchone()
        if not row:
            raise NotFoundError(tr("Order #{id} not found.", id=order_id))
        return _row_to_order(row)

    def list_orders(
        self,
        *,
        kind: str | None = None,
        project_id: int | None = None,
        status: str | None = None,
        client_id: int | None = None,
        overdue: bool = False,
        due_days: int | None = None,
        include_archived: bool = False,
        search: str | None = None,
        sort: str = "deadline",
    ) -> list[Order]:
        if kind not in {None, "commission", "ych"}:
            raise ValidationError(tr("Order type must be commission or ych."))
        if status:
            statuses = [item.strip() for item in status.split(",") if item.strip()]
            for item in statuses:
                if item not in COMMISSION_STATUSES and item not in YCH_SLOT_STATUSES:
                    raise ValidationError(tr("Unknown status: {status}", status=item))
        else:
            statuses = []
        query = ORDER_SELECT
        conditions: list[str] = []
        params: list[Any] = []
        effective = "o.deadline_date"
        if not include_archived:
            conditions.append("o.archived = 0")
            conditions.append("(p.id IS NULL OR p.status != 'archived')")
        if kind:
            conditions.append("o.kind = ?")
            params.append(kind)
        if project_id is not None:
            conditions.append("o.ych_project_id = ?")
            params.append(project_id)
        if client_id is not None:
            conditions.append("o.client_id = ?")
            params.append(client_id)
        if statuses:
            placeholders = ",".join("?" for _ in statuses)
            conditions.append(f"o.status IN ({placeholders})")
            params.extend(statuses)
        if overdue:
            conditions.append(f"{effective} IS NOT NULL AND {effective} < ?")
            conditions.append("o.status NOT IN ('open', 'done', 'delivered', 'cancelled')")
            params.append(date.today().isoformat())
        if due_days is not None:
            if due_days < 0:
                raise ValidationError(tr("The day horizon cannot be negative."))
            conditions.append(f"{effective} IS NOT NULL AND {effective} <= ?")
            conditions.append("o.status NOT IN ('open', 'done', 'delivered', 'cancelled')")
            params.append((date.today() + timedelta(days=due_days)).isoformat())
        if search:
            conditions.append(
                "(o.title LIKE ? OR c.name LIKE ? OR p.title LIKE ? "
                "OR o.description LIKE ? OR o.notes LIKE ? OR o.params_json LIKE ?)"
            )
            params.extend([_like(search)] * 6)
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        if sort == "deadline":
            query += (
                f" ORDER BY CASE WHEN {effective} IS NULL THEN 1 ELSE 0 END, "
                f"{effective} ASC, o.deadline_time ASC, o.id ASC"
            )
        elif sort == "created":
            query += " ORDER BY o.created_at DESC, o.id DESC"
        elif sort == "price":
            query += " ORDER BY o.price_minor DESC, o.id DESC"
        elif sort == "client":
            query += " ORDER BY c.name COLLATE NOCASE, o.id"
        elif sort == "status":
            query += " ORDER BY o.status, o.id"
        else:
            raise ValidationError(tr("Unknown sort: {sort}", sort=sort))
        with self.db.connection() as conn:
            rows = conn.execute(query, params).fetchall()
        return [_row_to_order(row) for row in rows]

    def count_open_slots(self) -> int:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM orders WHERE kind = 'ych' AND status = 'open' "
                "AND archived = 0"
            ).fetchone()
        return int(row[0])

    # ------------------------------------------------------------------ payments

    def add_payment(
        self,
        order_id: int,
        amount_minor: int,
        *,
        paid_at: str | None = None,
        method: str = "other",
        note: str = "",
    ) -> Payment:
        order = self.get_order(order_id)
        if amount_minor <= 0:
            raise ValidationError(tr("Payment amount must be greater than zero."))
        method = method.strip().lower()
        if method not in PAYMENT_METHODS:
            raise ValidationError(
                tr("Payment method must be one of: {methods}", methods=", ".join(PAYMENT_METHODS))
            )
        paid_at = parse_payment_date(paid_at)
        with self.db.connection() as conn:
            cursor = conn.execute(
                "INSERT INTO payments"
                "(order_id, amount_minor, currency, paid_at, method, note, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    order_id,
                    amount_minor,
                    order.currency,
                    paid_at,
                    method,
                    note.strip(),
                    now_iso(),
                ),
            )
            payment_id = int(cursor.lastrowid)
        return self.get_payment(payment_id)

    def get_payment(self, payment_id: int) -> Payment:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
        if not row:
            raise NotFoundError(tr("Payment #{id} not found.", id=payment_id))
        return _row_to_payment(row)

    def update_payment(
        self,
        payment_id: int,
        *,
        amount_minor: int | None = None,
        paid_at: str | None = None,
        method: str | None = None,
        note: str | None = None,
    ) -> Payment:
        current = self.get_payment(payment_id)
        fields: dict[str, Any] = {}
        if amount_minor is not None:
            if amount_minor <= 0:
                raise ValidationError(tr("Payment amount must be greater than zero."))
            fields["amount_minor"] = amount_minor
        if paid_at is not None:
            fields["paid_at"] = parse_payment_date(paid_at)
        if method is not None:
            method = method.strip().lower()
            if method not in PAYMENT_METHODS:
                raise ValidationError(tr("Unknown payment method."))
            fields["method"] = method
        if note is not None:
            fields["note"] = note.strip()
        if fields:
            assignments = ", ".join(f"{key} = ?" for key in fields)
            with self.db.connection() as conn:
                conn.execute(
                    f"UPDATE payments SET {assignments} WHERE id = ?",
                    (*fields.values(), payment_id),
                )
        return self.get_payment(current.id)

    def delete_payment(self, payment_id: int) -> None:
        self.get_payment(payment_id)
        with self.db.connection() as conn:
            conn.execute("DELETE FROM payments WHERE id = ?", (payment_id,))

    def list_payments(
        self,
        *,
        order_id: int | None = None,
        month: str | None = None,
        kind: str | None = None,
        currency: str | None = None,
    ) -> list[Payment]:
        query = (
            "SELECT pay.* FROM payments pay JOIN orders o ON o.id = pay.order_id "
            "LEFT JOIN ych_projects p ON p.id = o.ych_project_id"
        )
        conditions: list[str] = []
        params: list[Any] = []
        if order_id is not None:
            conditions.append("pay.order_id = ?")
            params.append(order_id)
        if kind:
            conditions.append("o.kind = ?")
            params.append(kind)
        if currency:
            conditions.append("pay.currency = ?")
            params.append(normalize_currency(currency))
        if month:
            start, end = parse_month(month)
            conditions.append("pay.paid_at >= ? AND pay.paid_at < ?")
            params.extend([start.isoformat(), end.isoformat()])
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY pay.paid_at DESC, pay.id DESC"
        with self.db.connection() as conn:
            rows = conn.execute(query, params).fetchall()
        return [_row_to_payment(row) for row in rows]

    # ----------------------------------------------------------------- dashboard

    def dashboard(self, due_soon_days: int | None = None) -> Dashboard:
        due_soon_days = self.config.due_soon_days if due_soon_days is None else due_soon_days
        due_soon_days = max(0, due_soon_days)
        today = date.today()
        orders = self.list_orders(include_archived=False)
        active = [order for order in orders if order.is_active]
        dashboard = Dashboard(
            active_count=sum(1 for order in active if order.status != "open"),
            open_slots=sum(1 for order in active if order.status == "open"),
            due_soon_days=due_soon_days,
            month=current_month(),
        )
        for order in active:
            if order.status == "open":
                continue
            deadline = order.deadline_date
            if not deadline:
                dashboard.no_deadline.append(order)
                continue
            parsed = date.fromisoformat(deadline)
            if parsed < today:
                dashboard.overdue.append(order)
            elif parsed == today:
                dashboard.today.append(order)
            elif parsed <= today + timedelta(days=due_soon_days):
                dashboard.soon.append(order)

        def sort_key(order: Order) -> tuple[str, str, int]:
            return (
                order.deadline_date or "9999-12-31",
                order.deadline_time or "99:99",
                order.id,
            )

        for bucket in (dashboard.overdue, dashboard.today, dashboard.soon):
            bucket.sort(key=sort_key)
        dashboard.no_deadline.sort(key=lambda order: (order.status, order.id))

        totals: dict[str, MoneyTotals] = {}
        for order in orders:
            if order.status in {"cancelled", "open"}:
                continue
            item = totals.setdefault(order.currency, MoneyTotals(currency=order.currency))
            item.expected_minor += order.price_minor
            item.received_minor += order.paid_minor
            item.outstanding_minor += order.balance_minor
            item.overpaid_minor += order.overpaid_minor
        dashboard.totals = sorted(totals.values(), key=lambda item: item.currency)

        month_received: dict[str, MoneyTotals] = {}
        for payment in self.list_payments(month=current_month()):
            item = month_received.setdefault(
                payment.currency, MoneyTotals(currency=payment.currency)
            )
            item.received_minor += payment.amount_minor
        dashboard.month_received = sorted(month_received.values(), key=lambda item: item.currency)
        return dashboard

    # --------------------------------------------------------------------- stats

    def earnings_report(
        self,
        month: str | None = None,
        *,
        kind: str | None = None,
        currency: str | None = None,
    ) -> EarningsReport:
        if kind not in {None, "commission", "ych"}:
            raise ValidationError(tr("Order type must be commission or ych."))
        if currency:
            currency = normalize_currency(currency)
        start: date | None = None
        end: date | None = None
        if month:
            start, end = parse_month(month)
        orders = self.list_orders(include_archived=False, kind=kind)
        if currency:
            orders = [order for order in orders if order.currency == currency]
        orders = [
            order
            for order in orders
            if order.status not in {"cancelled", "open"}
            and (
                start is None
                or (
                    order.deadline_date is not None
                    and start <= date.fromisoformat(order.deadline_date) < end
                )
            )
        ]
        payments = self.list_payments(month=month, kind=kind, currency=currency)
        rows: dict[tuple[str, str], EarningsRow] = {}
        for order in orders:
            row = rows.setdefault(
                (order.currency, order.kind),
                EarningsRow(currency=order.currency, kind=order.kind),
            )
            row.expected_minor += order.price_minor
            row.outstanding_minor += order.balance_minor
            row.overpaid_minor += order.overpaid_minor
            row.orders_count += 1
            if order.price_minor > 0 and order.paid_minor >= order.price_minor:
                row.paid_orders += 1
        for payment in payments:
            order = next((item for item in orders if item.id == payment.order_id), None)
            order_kind = order.kind if order else None
            if order_kind is None:
                with self.db.connection() as conn:
                    row = conn.execute(
                        "SELECT kind FROM orders WHERE id = ?", (payment.order_id,)
                    ).fetchone()
                order_kind = str(row["kind"]) if row else "commission"
            row = rows.setdefault(
                (payment.currency, order_kind),
                EarningsRow(currency=payment.currency, kind=order_kind),
            )
            row.received_minor += payment.amount_minor
        return EarningsReport(
            month=month,
            rows=sorted(rows.values(), key=lambda row: (row.currency, row.kind)),
            payments=payments,
        )

    # -------------------------------------------------------------------- export

    def export_data(self) -> dict[str, Any]:
        clients = self.list_clients(include_archived=True)
        projects = self.list_ych_projects(include_archived=True)
        orders = self.list_orders(include_archived=True)
        payments = self.list_payments()
        return {
            "app": "commtrack",
            "version": 1,
            "exported_at": now_iso(),
            "clients": [client_to_dict(client) for client in clients],
            "ych_projects": [project_to_dict(project) for project in projects],
            "orders": [
                order_to_dict(order, self.list_payments(order_id=order.id)) for order in orders
            ],
            "payments": [
                {
                    "id": payment.id,
                    "order_id": payment.order_id,
                    "amount_minor": payment.amount_minor,
                    "currency": payment.currency,
                    "paid_at": payment.paid_at,
                    "method": payment.method,
                    "note": payment.note,
                }
                for payment in payments
            ],
        }

    def export_json(self, path: str | Path | None = None) -> str:
        text = json.dumps(self.export_data(), ensure_ascii=False, indent=2)
        if path is None:
            return text
        destination = Path(path).expanduser()
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(text, encoding="utf-8")
        return str(destination)

    def export_csv(self, path: str | Path) -> str:
        destination = Path(path).expanduser()
        if destination.suffix.lower() == ".csv":
            orders_path = destination
            payments_path = None
        else:
            destination.mkdir(parents=True, exist_ok=True)
            orders_path = destination / "orders.csv"
            payments_path = destination / "payments.csv"
        orders = self.list_orders(include_archived=True)
        orders_path.parent.mkdir(parents=True, exist_ok=True)
        with orders_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(
                [
                    "id",
                    "kind",
                    "title",
                    "client",
                    "project",
                    "slot",
                    "status",
                    "deadline_date",
                    "deadline_time",
                    "deadline_days",
                    "price",
                    "currency",
                    "paid",
                    "balance",
                    "payment_state",
                    "description",
                    "params",
                    "notes",
                    "archived",
                ]
            )
            for order in orders:
                writer.writerow(
                    [
                        order.id,
                        order.kind,
                        order.title,
                        order.client_name or "",
                        order.project_title or "",
                        order.slot_number or "",
                        order.status,
                        order.deadline_date or "",
                        order.deadline_time or "",
                        order.deadline_days if order.deadline_days is not None else "",
                        format_money_plain(order.price_minor, order.currency),
                        order.currency,
                        format_money_plain(order.paid_minor, order.currency),
                        format_money_plain(order.balance_minor, order.currency),
                        order.payment_state,
                        order.description,
                        json.dumps(order.params, ensure_ascii=False),
                        order.notes,
                        int(order.archived),
                    ]
                )
        if payments_path is not None:
            payments = self.list_payments()
            with payments_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    ["id", "order_id", "amount", "currency", "paid_at", "method", "note"]
                )
                for payment in payments:
                    writer.writerow(
                        [
                            payment.id,
                            payment.order_id,
                            format_money_plain(payment.amount_minor, payment.currency),
                            payment.currency,
                            payment.paid_at,
                            payment.method,
                            payment.note,
                        ]
                    )
        return str(orders_path)

    def backup(self, path: str | Path | None = None) -> Path:
        if path is None:
            destination = backups_dir() / f"commtrack-{datetime.now():%Y%m%d-%H%M%S}.db"
        else:
            destination = Path(path).expanduser()
        return self.db.backup(destination)

    # ------------------------------------------------------------------- helpers

    def _validated_deadline(
        self, date_value: str | None, time_value: str | None
    ) -> tuple[str | None, str | None]:
        if date_value in (None, ""):
            if time_value:
                raise ValidationError(tr("A deadline time was provided without a date."))
            return None, None
        parsed_date = parse_date(str(date_value))
        if time_value in (None, ""):
            return parsed_date.isoformat(), None
        try:
            parsed = datetime.strptime(str(time_value).strip(), "%H:%M").time()
        except ValueError as exc:
            raise ValidationError(tr("Deadline time must use HH:MM format.")) from exc
        return parsed_date.isoformat(), parsed.strftime("%H:%M")
