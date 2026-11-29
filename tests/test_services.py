from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from commtrack.services import NotFoundError
from commtrack.validation import ValidationError, format_money


def test_clients_and_contacts(service):
    client = service.add_client(
        "Alice",
        notes="постоянный заказчик",
        contacts=[{"platform": "telegram", "handle": "alice"}],
    )
    assert client.contacts[0].url == "https://t.me/alice"
    assert client.contacts[0].is_primary is True

    discord = service.add_contact(client.id, "discord", "123456789")
    assert discord.url == "https://discord.com/users/123456789"
    assert discord.is_primary is False

    updated = service.update_contact(discord.id, handle="987654321")
    assert updated.url == "https://discord.com/users/987654321"

    service.remove_contact(discord.id)
    assert len(service.get_client(client.id).contacts) == 1

    with pytest.raises(ValidationError):
        service.add_contact(client.id, "vk", "alice")


def test_commission_lifecycle(service, client):
    deadline = (date.today() + timedelta(days=5)).isoformat()
    order = service.add_commission(
        "Portrait",
        client_id=client.id,
        price_minor=500000,
        deadline_date=deadline,
        params={"size": "A4"},
    )
    assert order.price_minor == 500000
    assert order.balance_minor == 500000
    assert order.payment_state == "unpaid"
    assert order.client_name == "Alice"
    assert order.params["size"] == "A4"

    payment = service.add_payment(order.id, 200000, method="card")
    assert payment.currency == "RUB"
    updated = service.get_order(order.id)
    assert updated.paid_minor == 200000
    assert updated.balance_minor == 300000
    assert updated.payment_state == "partial"

    service.update_order(order.id, status="in_progress", title="Portrait v2")
    updated = service.get_order(order.id)
    assert updated.status == "in_progress"
    assert updated.title == "Portrait v2"

    service.set_deadline(order.id, None, None)
    assert service.get_order(order.id).deadline_date is None

    service.set_status(order.id, "delivered")
    delivered = service.get_order(order.id)
    assert delivered.completed_at
    assert delivered.delivered_at

    service.delete_order(order.id)
    with pytest.raises(NotFoundError):
        service.get_order(order.id)
    assert service.list_payments(order_id=order.id) == []


def test_order_filters(service, client):
    today = date.today()
    overdue = service.add_commission(
        "Overdue", client_id=client.id, deadline_date=(today - timedelta(days=1)).isoformat()
    )
    service.add_commission(
        "Soon", client_id=client.id, deadline_date=(today + timedelta(days=2)).isoformat()
    )
    no_deadline = service.add_commission("No deadline", client_id=client.id)
    assert [order.id for order in service.list_orders(overdue=True)] == [overdue.id]
    assert len(service.list_orders(due_days=3)) == 2
    assert service.list_orders(search="Soon")[0].title == "Soon"
    assert service.list_orders(client_id=client.id)
    service.archive_order(no_deadline.id)
    assert all(order.id != no_deadline.id for order in service.list_orders())
    assert any(order.id == no_deadline.id for order in service.list_orders(include_archived=True))


def test_ych_project_and_slots(service, client):
    project = service.add_ych_project(
        "YCH Autumn",
        base_price_minor=300000,
        slots_total=2,
        deadline_date=(date.today() + timedelta(days=10)).isoformat(),
        auto_create_slots=True,
    )
    assert project.slots_created == 2
    assert project.slots_open == 2
    assert project.expected_minor == 600000

    slots = service.list_ych_slots(project.id)
    assert len(slots) == 2
    assert slots[0].effective_deadline_date == project.deadline_date
    assert slots[0].deadline_from_project is True

    slot = service.add_ych_slot(project.id, client_id=client.id, price_minor=350000)
    assert slot.slot_number == 3
    assert slot.status == "reserved"
    assert slot.client_name == "Alice"
    assert service.get_ych_project(project.id).slots_total == 3

    service.add_payment(slot.id, 100000)
    project = service.get_ych_project(project.id)
    assert project.paid_minor == 100000
    assert project.outstanding_minor > 0

    with pytest.raises(ValidationError):
        service.add_ych_slot(project.id, slot_number=1)
    with pytest.raises(ValidationError):
        service.add_ych_slot(project.id, client_id=None, status="reserved")

    service.update_order(slot.id, deadline_date=(date.today() + timedelta(days=3)).isoformat())
    slot = service.get_order(slot.id)
    assert slot.deadline_from_project is False

    with pytest.raises(ValidationError):
        service.update_order(slot.id, currency="USD")

    service.archive_ych_project(project.id)
    assert all(item.id != project.id for item in service.list_ych_projects())
    assert service.list_orders(kind="ych", project_id=project.id) == []
    service.update_ych_project(project.id, status="open")
    assert service.list_orders(kind="ych", project_id=project.id)


def test_dashboard(service, client):
    today = date.today()
    overdue = service.add_commission(
        "Overdue",
        client_id=client.id,
        price_minor=100000,
        deadline_date=(today - timedelta(days=2)).isoformat(),
    )
    today_order = service.add_commission(
        "Today",
        client_id=client.id,
        price_minor=200000,
        deadline_date=today.isoformat(),
    )
    soon = service.add_commission(
        "Soon",
        client_id=client.id,
        price_minor=300000,
        deadline_date=(today + timedelta(days=2)).isoformat(),
    )
    no_deadline = service.add_commission("No deadline", client_id=client.id, price_minor=400000)
    service.add_payment(today_order.id, 50000)

    dashboard = service.dashboard()
    assert [order.id for order in dashboard.overdue] == [overdue.id]
    assert [order.id for order in dashboard.today] == [today_order.id]
    assert [order.id for order in dashboard.soon] == [soon.id]
    assert no_deadline.id in [order.id for order in dashboard.no_deadline]
    assert dashboard.totals[0].expected_minor == 1000000
    assert dashboard.totals[0].received_minor == 50000
    assert dashboard.totals[0].outstanding_minor == 950000
    assert dashboard.month_received[0].received_minor == 50000


def test_earnings_and_export(service, client, tmp_path):
    order = service.add_commission(
        "Portrait",
        client_id=client.id,
        price_minor=500000,
        deadline_date=date.today().isoformat(),
    )
    service.add_payment(order.id, 250000, paid_at=date.today().isoformat())
    ych = service.add_ych_project(
        "YCH", base_price_minor=100000, slots_total=1, auto_create_slots=True
    )
    slot = service.list_ych_slots(ych.id)[0]
    service.update_order(slot.id, client_id=client.id, status="reserved")
    service.add_payment(slot.id, 100000, paid_at=date.today().isoformat())

    report = service.earnings_report(month=date.today().strftime("%Y-%m"))
    assert report.rows
    assert {row.kind for row in report.rows} == {"commission", "ych"}
    assert sum(row.received_minor for row in report.rows) == 350000

    only_commissions = service.earnings_report(kind="commission")
    assert all(row.kind == "commission" for row in only_commissions.rows)

    json_text = service.export_json()
    data = json.loads(json_text)
    assert data["app"] == "commtrack"
    assert len(data["clients"]) == 1
    assert len(data["orders"]) == 2
    assert len(data["payments"]) == 2

    json_path = tmp_path / "export.json"
    assert service.export_json(json_path) == str(json_path)
    assert json_path.exists()

    csv_path = tmp_path / "csv"
    service.export_csv(csv_path)
    assert (csv_path / "orders.csv").exists()
    assert (csv_path / "payments.csv").exists()

    backup_path = tmp_path / "backup.db"
    service.backup(backup_path)
    assert backup_path.exists()


def test_currency_and_search(service, client):
    order = service.add_commission(
        "USD order",
        client_id=client.id,
        price_minor=10000,
        currency="USD",
        description="neon portrait",
    )
    service.add_payment(order.id, 5000)
    with pytest.raises(ValidationError):
        service.update_order(order.id, currency="EUR")

    assert service.list_orders(search="neon")[0].id == order.id
    report = service.earnings_report(currency="USD")
    assert report.rows[0].currency == "USD"
    assert format_money(report.rows[0].expected_minor, "USD").endswith("USD")
