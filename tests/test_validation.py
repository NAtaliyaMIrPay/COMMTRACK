from __future__ import annotations

from datetime import date, timedelta

import pytest

from commtrack.i18n import set_locale
from commtrack.validation import (
    ValidationError,
    compute_deadline_from_created,
    deadline_days_label,
    format_deadline,
    format_money,
    format_money_plain,
    parse_date,
    parse_deadline,
    parse_money,
    parse_month,
    parse_params,
    validate_contact,
    validate_deadline_days,
)


def test_money_roundtrip_rub():
    assert parse_money("5 000,50", "RUB") == 500050
    assert parse_money("5000.5", "RUB") == 500050
    assert parse_money("5,000.50", "RUB") == 500050
    assert format_money(500050, "RUB") == "5,000.50 RUB"
    assert format_money_plain(500050, "RUB") == "5000.50"


def test_money_zero_decimal_currency():
    assert parse_money("1500", "JPY") == 1500
    assert format_money(1500, "JPY") == "1,500 JPY"


def test_money_rejects_negative():
    with pytest.raises(ValidationError):
        parse_money("-1", "RUB")


def test_dates_and_deadline():
    today = date.today()
    assert parse_date("today") == today
    assert parse_date("tomorrow") == today + timedelta(days=1)
    assert parse_date("+7d") == today + timedelta(days=7)
    assert parse_date("05.12.2026") == date(2026, 12, 5)
    assert parse_deadline("2026-12-05 18:00") == ("2026-12-05", "18:00")
    assert parse_deadline("+7d 09:30") == (
        (today + timedelta(days=7)).isoformat(),
        "09:30",
    )
    assert parse_deadline("-") == (None, None)
    with pytest.raises(ValidationError):
        parse_deadline("не дата")


def test_month_and_params():
    start, end = parse_month("2026-11")
    assert start == date(2026, 11, 1)
    assert end == date(2026, 12, 1)
    assert parse_params("size=A4\nnsfw=no") == {"size": "A4", "nsfw": "no"}
    with pytest.raises(ValidationError):
        parse_params("bad line")


def test_contacts():
    handle, url = validate_contact("telegram", "@alice")
    assert handle == "alice"
    assert url == "https://t.me/alice"
    handle, url = validate_contact("discord", "123456789")
    assert handle == "123456789"
    assert url == "https://discord.com/users/123456789"
    handle, url = validate_contact("discord", "alice")
    assert handle == "alice"
    assert url is None
    with pytest.raises(ValidationError):
        validate_contact("vk", "alice")


def test_deadline_interval_helpers():
    assert validate_deadline_days("14") == 14
    assert validate_deadline_days(None) is None
    with pytest.raises(ValidationError):
        validate_deadline_days(-1)
    assert deadline_days_label(1) == "1 day"
    assert deadline_days_label(3) == "3 days"
    assert deadline_days_label(14) == "14 days"
    assert deadline_days_label(21) == "21 days"
    assert compute_deadline_from_created("2026-11-29T12:00:00", 7, "18:00") == (
        "2026-12-06",
        "18:00",
    )
    assert compute_deadline_from_created("2026-11-29", 0) == ("2026-11-29", None)


def test_russian_formatting():
    set_locale("ru")
    assert format_money(500050, "RUB") == "5\u00a0000,50 RUB"
    assert format_deadline("2026-12-05", "18:00") == "05.12.2026 18:00"
    assert deadline_days_label(3) == "3 дня"
    set_locale("en")
