from __future__ import annotations

from datetime import date

from rich.text import Text

from commtrack.i18n import plural_days, tr
from commtrack.models import Contact, Order, status_label
from commtrack.validation import format_deadline, format_money

PAYMENT_STATE_LABELS = {
    "unpaid": "Unpaid",
    "partial": "Partial",
    "paid": "Paid",
    "overpaid": "Overpaid",
}

PAYMENT_STATE_STYLES = {
    "unpaid": "red",
    "partial": "yellow",
    "paid": "green",
    "overpaid": "magenta",
}

STATUS_STYLES = {
    "open": "cyan",
    "inquiry": "dim",
    "accepted": "blue",
    "reserved": "blue",
    "in_progress": "yellow",
    "waiting_client": "magenta",
    "review": "bright_blue",
    "done": "green",
    "delivered": "green",
    "cancelled": "red",
}


def payment_state_label(state: str) -> str:
    return tr(PAYMENT_STATE_LABELS.get(state, state))


def deadline_info(order: Order, due_soon_days: int = 3) -> tuple[str, str]:
    if not order.deadline_date:
        return "—", "dim"
    text = format_deadline(order.deadline_date, order.deadline_time)
    if order.is_terminal:
        return text, "dim"
    parsed = date.fromisoformat(order.deadline_date)
    today = date.today()
    delta = (parsed - today).days
    if delta < 0:
        return f"{text} · {tr('overdue')}", "bold red"
    if delta == 0:
        return f"{text} · {tr('today')}", "bold yellow"
    if delta <= due_soon_days:
        return f"{text} · {tr('in {days}', days=plural_days(delta))}", "yellow"
    return text, ""


def deadline_text(order: Order) -> str:
    return format_deadline(order.deadline_date, order.deadline_time)


def rich_deadline(order: Order, due_soon_days: int = 3) -> Text:
    text, style = deadline_info(order, due_soon_days)
    return Text(text, style=style)


def rich_status(order: Order) -> Text:
    return Text(status_label(order.status), style=STATUS_STYLES.get(order.status, ""))


def rich_payment_state(order: Order) -> Text:
    return Text(
        payment_state_label(order.payment_state),
        style=PAYMENT_STATE_STYLES.get(order.payment_state, ""),
    )


def rich_money(minor: int, currency: str, style: str = "") -> Text:
    return Text(format_money(minor, currency), style=style)


def contact_pill(contact: Contact | None, platform: str) -> Text:
    if contact is None:
        return Text("")
    if platform == "telegram":
        return Text(" TG ", style="bold white on #229ED9", no_wrap=True)
    return Text(" DS ", style="bold white on #5865F2", no_wrap=True)


def contact_text(contact: Contact) -> str:
    if contact.url:
        return f"{contact.platform_label}: {contact.display}"
    return f"{contact.platform_label}: {contact.display} {tr('(copy)')}"


def rich_contact(contact: Contact) -> Text:
    text = Text(f"{contact.platform_label}: ")
    label = contact.display
    if contact.url:
        text.append(label, style=f"link {contact.url}")
    else:
        text.append(label)
    if contact.note:
        text.append(f" · {contact.note}", style="dim")
    return text


def order_client_label(order: Order) -> str:
    return order.client_name or "—"


def order_project_label(order: Order) -> str:
    if order.kind == "ych" and order.project_title:
        return tr(
            "{project} · slot {number}", project=order.project_title, number=order.slot_number
        )
    return "—"
