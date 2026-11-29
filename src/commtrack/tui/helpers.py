from __future__ import annotations

from textual.app import App

from commtrack.formatting import format_deadline
from commtrack.i18n import tr
from commtrack.models import (
    PAYMENT_METHOD_LABELS,
    PAYMENT_METHODS,
    PROJECT_STATUS_LABELS,
    PROJECT_STATUSES,
    Contact,
    Order,
    status_label,
)
from commtrack.services import CommTrack
from commtrack.validation import ValidationError, format_money, validate_contact


def client_options(service: CommTrack, include_none: bool = True) -> list[tuple[str, int]]:
    options: list[tuple[str, int]] = []
    if include_none:
        options.append((tr("No client"), 0))
    options.extend(
        (f"#{client.id} · {client.name}", client.id)
        for client in service.list_clients(include_archived=False)
    )
    return options


def status_options(kind: str) -> list[tuple[str, str]]:
    from commtrack.models import allowed_statuses

    return [(status_label(status), status) for status in allowed_statuses(kind)]


def method_options() -> list[tuple[str, str]]:
    return [(tr(PAYMENT_METHOD_LABELS[method]), method) for method in PAYMENT_METHODS]


def platform_options() -> list[tuple[str, str]]:
    return [("Telegram", "telegram"), ("Discord", "discord")]


def project_status_options() -> list[tuple[str, str]]:
    return [(tr(PROJECT_STATUS_LABELS[status]), status) for status in PROJECT_STATUSES]


def deadline_display(order: Order) -> str:
    return format_deadline(order.deadline_date, order.deadline_time)


def money_text(minor: int, currency: str) -> str:
    return format_money(minor, currency)


def copy_text(app: App, text: str) -> bool:
    try:
        app.copy_to_clipboard(text)
        return True
    except Exception:
        return False


def resolve_contact_url(contact: Contact) -> str | None:
    if contact.url:
        return contact.url
    try:
        _, url = validate_contact(contact.platform, contact.handle)
    except ValidationError:
        return None
    return url


def activate_contact(app: App, contact: Contact) -> str:
    url = resolve_contact_url(contact)
    if url:
        try:
            app.open_url(url)
            return "opened"
        except Exception:
            return "failed"
    if copy_text(app, contact.handle):
        return "copied"
    return "failed"


def open_contact(app: App, contact: Contact) -> bool:
    return activate_contact(app, contact) != "failed"
