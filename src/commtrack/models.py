from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

COMMISSION_STATUSES: tuple[str, ...] = (
    "inquiry",
    "accepted",
    "in_progress",
    "waiting_client",
    "review",
    "done",
    "delivered",
    "cancelled",
)

YCH_SLOT_STATUSES: tuple[str, ...] = (
    "open",
    "reserved",
    "in_progress",
    "waiting_client",
    "review",
    "done",
    "delivered",
    "cancelled",
)

TERMINAL_STATUSES = frozenset({"done", "delivered", "cancelled"})
ACTIVE_STATUSES = frozenset(set(COMMISSION_STATUSES) | set(YCH_SLOT_STATUSES)) - TERMINAL_STATUSES

STATUS_LABELS: dict[str, str] = {
    "open": "Свободен",
    "inquiry": "Запрос",
    "accepted": "Принят",
    "reserved": "Забронирован",
    "in_progress": "В работе",
    "waiting_client": "Ждёт заказчика",
    "review": "На проверке",
    "done": "Готов",
    "delivered": "Выдан",
    "cancelled": "Отменён",
}

PROJECT_STATUSES: tuple[str, ...] = ("open", "closed", "archived")
PROJECT_STATUS_LABELS = {
    "open": "Набор открыт",
    "closed": "Набор закрыт",
    "archived": "Архив",
}

PLATFORM_LABELS = {
    "telegram": "Telegram",
    "discord": "Discord",
}

PAYMENT_METHODS: tuple[str, ...] = (
    "card",
    "bank",
    "paypal",
    "boosty",
    "kofi",
    "crypto",
    "cash",
    "other",
)

PAYMENT_METHOD_LABELS = {
    "card": "Карта",
    "bank": "Банковский перевод",
    "paypal": "PayPal",
    "boosty": "Boosty",
    "kofi": "Ko-fi",
    "crypto": "Криптовалюта",
    "cash": "Наличные",
    "other": "Другое",
}


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status)


def allowed_statuses(kind: str) -> tuple[str, ...]:
    return YCH_SLOT_STATUSES if kind == "ych" else COMMISSION_STATUSES


def kind_label(kind: str) -> str:
    return "YCH" if kind == "ych" else "Коммишка"


@dataclass(slots=True)
class Contact:
    id: int
    client_id: int
    platform: str
    handle: str
    url: str | None = None
    is_primary: bool = False
    note: str = ""
    created_at: str = ""

    @property
    def platform_label(self) -> str:
        return PLATFORM_LABELS.get(self.platform, self.platform)

    @property
    def display(self) -> str:
        if self.platform == "telegram" and not self.handle.startswith("@"):
            return f"@{self.handle}"
        return self.handle


@dataclass(slots=True)
class Client:
    id: int
    name: str
    notes: str = ""
    archived: bool = False
    created_at: str = ""
    updated_at: str = ""
    contacts: list[Contact] = field(default_factory=list)

    @property
    def primary_contact(self) -> Contact | None:
        for contact in self.contacts:
            if contact.is_primary:
                return contact
        return self.contacts[0] if self.contacts else None

    def contact_for(self, platform: str) -> Contact | None:
        for contact in self.contacts:
            if contact.platform == platform:
                return contact
        return None


@dataclass(slots=True)
class Order:
    id: int
    kind: str
    title: str
    status: str
    currency: str
    price_minor: int = 0
    client_id: int | None = None
    ych_project_id: int | None = None
    slot_number: int | None = None
    deadline_date: str | None = None
    deadline_time: str | None = None
    start_date: str | None = None
    description: str = ""
    params: dict[str, str] = field(default_factory=dict)
    notes: str = ""
    archived: bool = False
    created_at: str = ""
    updated_at: str = ""
    completed_at: str | None = None
    delivered_at: str | None = None
    client_name: str | None = None
    project_title: str | None = None
    project_deadline_date: str | None = None
    project_deadline_time: str | None = None
    paid_minor: int = 0

    @property
    def effective_deadline_date(self) -> str | None:
        return self.deadline_date or self.project_deadline_date

    @property
    def effective_deadline_time(self) -> str | None:
        return self.deadline_time or self.project_deadline_time

    @property
    def deadline_from_project(self) -> bool:
        return self.deadline_date is None and self.project_deadline_date is not None

    @property
    def is_terminal(self) -> bool:
        return self.status in TERMINAL_STATUSES

    @property
    def is_active(self) -> bool:
        return not self.archived and not self.is_terminal

    @property
    def is_open_slot(self) -> bool:
        return self.kind == "ych" and self.status == "open"

    @property
    def balance_minor(self) -> int:
        return max(self.price_minor - self.paid_minor, 0)

    @property
    def overpaid_minor(self) -> int:
        return max(self.paid_minor - self.price_minor, 0)

    @property
    def payment_state(self) -> str:
        if self.paid_minor <= 0:
            return "unpaid"
        if self.paid_minor < self.price_minor:
            return "partial"
        if self.paid_minor == self.price_minor:
            return "paid"
        return "overpaid"

    @property
    def status_label(self) -> str:
        return status_label(self.status)

    @property
    def kind_label(self) -> str:
        return kind_label(self.kind)

    @property
    def display_name(self) -> str:
        if self.kind == "ych" and self.slot_number is not None:
            return f"#{self.slot_number} {self.title}"
        return self.title


@dataclass(slots=True)
class Payment:
    id: int
    order_id: int
    amount_minor: int
    currency: str
    paid_at: str
    method: str = "other"
    note: str = ""
    created_at: str = ""

    @property
    def method_label(self) -> str:
        return PAYMENT_METHOD_LABELS.get(self.method, self.method)


@dataclass(slots=True)
class YchProject:
    id: int
    title: str
    currency: str
    base_price_minor: int = 0
    description: str = ""
    slots_total: int = 0
    deadline_date: str | None = None
    deadline_time: str | None = None
    status: str = "open"
    created_at: str = ""
    updated_at: str = ""
    slots_created: int = 0
    expected_minor: int = 0
    paid_minor: int = 0
    slots_open: int = 0
    slots_active: int = 0

    @property
    def status_label(self) -> str:
        return PROJECT_STATUS_LABELS.get(self.status, self.status)

    @property
    def outstanding_minor(self) -> int:
        return max(self.expected_minor - self.paid_minor, 0)

    @property
    def overpaid_minor(self) -> int:
        return max(self.paid_minor - self.expected_minor, 0)


@dataclass(slots=True)
class MoneyTotals:
    currency: str
    expected_minor: int = 0
    received_minor: int = 0
    outstanding_minor: int = 0
    overpaid_minor: int = 0


@dataclass(slots=True)
class Dashboard:
    overdue: list[Order] = field(default_factory=list)
    today: list[Order] = field(default_factory=list)
    soon: list[Order] = field(default_factory=list)
    no_deadline: list[Order] = field(default_factory=list)
    active_count: int = 0
    open_slots: int = 0
    totals: list[MoneyTotals] = field(default_factory=list)
    month_received: list[MoneyTotals] = field(default_factory=list)
    month: str = ""
    due_soon_days: int = 3


@dataclass(slots=True)
class EarningsRow:
    currency: str
    kind: str
    expected_minor: int = 0
    received_minor: int = 0
    outstanding_minor: int = 0
    overpaid_minor: int = 0
    orders_count: int = 0
    paid_orders: int = 0


@dataclass(slots=True)
class EarningsReport:
    month: str | None
    rows: list[EarningsRow] = field(default_factory=list)
    payments: list[Payment] = field(default_factory=list)


def order_to_dict(order: Order, payments: list[Payment] | None = None) -> dict[str, Any]:
    return {
        "id": order.id,
        "kind": order.kind,
        "title": order.title,
        "client_id": order.client_id,
        "client_name": order.client_name,
        "ych_project_id": order.ych_project_id,
        "project_title": order.project_title,
        "slot_number": order.slot_number,
        "status": order.status,
        "deadline_date": order.effective_deadline_date,
        "deadline_time": order.effective_deadline_time,
        "start_date": order.start_date,
        "price_minor": order.price_minor,
        "currency": order.currency,
        "paid_minor": order.paid_minor,
        "balance_minor": order.balance_minor,
        "overpaid_minor": order.overpaid_minor,
        "payment_state": order.payment_state,
        "description": order.description,
        "params": order.params,
        "notes": order.notes,
        "archived": order.archived,
        "created_at": order.created_at,
        "updated_at": order.updated_at,
        "completed_at": order.completed_at,
        "delivered_at": order.delivered_at,
        "payments": [
            {
                "id": payment.id,
                "amount_minor": payment.amount_minor,
                "currency": payment.currency,
                "paid_at": payment.paid_at,
                "method": payment.method,
                "note": payment.note,
            }
            for payment in (payments or [])
        ],
    }


def client_to_dict(client: Client) -> dict[str, Any]:
    return {
        "id": client.id,
        "name": client.name,
        "notes": client.notes,
        "archived": client.archived,
        "created_at": client.created_at,
        "updated_at": client.updated_at,
        "contacts": [
            {
                "id": contact.id,
                "platform": contact.platform,
                "handle": contact.handle,
                "url": contact.url,
                "is_primary": contact.is_primary,
                "note": contact.note,
            }
            for contact in client.contacts
        ],
    }


def project_to_dict(project: YchProject) -> dict[str, Any]:
    return {
        "id": project.id,
        "title": project.title,
        "description": project.description,
        "base_price_minor": project.base_price_minor,
        "currency": project.currency,
        "slots_total": project.slots_total,
        "deadline_date": project.deadline_date,
        "deadline_time": project.deadline_time,
        "status": project.status,
        "created_at": project.created_at,
        "updated_at": project.updated_at,
        "slots_created": project.slots_created,
        "expected_minor": project.expected_minor,
        "paid_minor": project.paid_minor,
    }
