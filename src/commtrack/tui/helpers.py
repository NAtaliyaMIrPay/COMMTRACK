from __future__ import annotations

from textual.app import App

from commtrack.formatting import format_deadline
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
from commtrack.validation import format_money


def client_options(service: CommTrack, include_none: bool = True) -> list[tuple[str, int]]:
    options: list[tuple[str, int]] = []
    if include_none:
        options.append(("— без заказчика —", 0))
    options.extend(
        (f"#{client.id} · {client.name}", client.id)
        for client in service.list_clients(include_archived=False)
    )
    return options


def status_options(kind: str) -> list[tuple[str, str]]:
    from commtrack.models import allowed_statuses

    return [(status_label(status), status) for status in allowed_statuses(kind)]


def method_options() -> list[tuple[str, str]]:
    return [(PAYMENT_METHOD_LABELS[method], method) for method in PAYMENT_METHODS]


def platform_options() -> list[tuple[str, str]]:
    return [("Telegram", "telegram"), ("Discord", "discord")]


def project_status_options() -> list[tuple[str, str]]:
    return [(PROJECT_STATUS_LABELS[status], status) for status in PROJECT_STATUSES]


def deadline_value(order: Order) -> str:
    if not order.deadline_date:
        return ""
    text = order.deadline_date
    if order.deadline_time:
        text += f" {order.deadline_time}"
    return text


def deadline_display(order: Order) -> str:
    return format_deadline(order.effective_deadline_date, order.effective_deadline_time)


def money_text(minor: int, currency: str) -> str:
    return format_money(minor, currency)


def copy_text(app: App, text: str) -> bool:
    try:
        app.copy_to_clipboard(text)
        return True
    except Exception:
        return False


def open_contact(app: App, contact: Contact) -> bool:
    if contact.url:
        try:
            app.open_url(contact.url)
            return True
        except Exception:
            return False
    return copy_text(app, contact.handle)
