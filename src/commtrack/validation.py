from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from urllib.parse import quote, urlparse

from commtrack.config import normalize_currency
from commtrack.i18n import get_locale, plural_days, tr

DEADLINE_PRESETS: tuple[tuple[str, int], ...] = (
    ("1 day", 1),
    ("3 days", 3),
    ("7 days", 7),
    ("14 days", 14),
    ("30 days", 30),
    ("60 days", 60),
    ("90 days", 90),
)

CURRENCY_EXPONENTS: dict[str, int] = {
    "BIF": 0,
    "CLP": 0,
    "DJF": 0,
    "GNF": 0,
    "ISK": 0,
    "JPY": 0,
    "KMF": 0,
    "KRW": 0,
    "PYG": 0,
    "RWF": 0,
    "UGX": 0,
    "VND": 0,
    "VUV": 0,
    "XAF": 0,
    "XOF": 0,
    "XPF": 0,
    "BHD": 3,
    "IQD": 3,
    "JOD": 3,
    "KWD": 3,
    "LYD": 3,
    "OMR": 3,
    "TND": 3,
}


class ValidationError(ValueError):
    """User-facing validation error."""


def currency_exponent(currency: str) -> int:
    return CURRENCY_EXPONENTS.get(currency.upper(), 2)


def parse_money(value: str | int | float | Decimal, currency: str) -> int:
    currency = normalize_currency(currency)
    exponent = currency_exponent(currency)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        value = str(value)
    text = str(value).strip()
    if not text:
        raise ValidationError(tr("Amount is required."))
    for token in (currency, "₽", "$", "€", "£", "¥", "руб.", "руб", "р."):
        text = text.replace(token, " ")
    text = text.replace("\u00a0", " ").replace("\u202f", " ").replace(" ", "")
    if not text:
        raise ValidationError(tr("Amount is required."))
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        amount = Decimal(text)
    except InvalidOperation as exc:
        raise ValidationError(tr("Could not parse amount: {value!r}", value=value)) from exc
    if amount < 0:
        raise ValidationError(tr("Amount cannot be negative."))
    quantum = Decimal(1).scaleb(-exponent)
    try:
        amount = amount.quantize(quantum, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValidationError(tr("Could not parse amount: {value!r}", value=value)) from exc
    return int(amount.scaleb(exponent))


def format_money(minor: int | None, currency: str) -> str:
    currency = normalize_currency(currency)
    exponent = currency_exponent(currency)
    value = Decimal(int(minor or 0)).scaleb(-exponent)
    rendered = f"{value:,.{exponent}f}"
    if get_locale() == "ru":
        rendered = rendered.replace(",", "\u00a0").replace(".", ",")
    return f"{rendered} {currency}"


def format_money_plain(minor: int | None, currency: str) -> str:
    currency = normalize_currency(currency)
    exponent = currency_exponent(currency)
    value = Decimal(int(minor or 0)).scaleb(-exponent)
    return f"{value:.{exponent}f}"


def parse_date(value: str) -> date:
    text = value.strip()
    if not text:
        raise ValidationError(tr("Date is required."))
    lowered = text.lower()
    today = date.today()
    if lowered in {"today", "сегодня", "сейчас"}:
        return today
    if lowered in {"tomorrow", "завтра"}:
        return today + timedelta(days=1)
    match = re.fullmatch(r"\+?(\d+)d", lowered)
    if match:
        return today + timedelta(days=int(match.group(1)))
    match = re.fullmatch(r"через\s+(\d+)\s+(?:день|дня|дней)", lowered)
    if match:
        return today + timedelta(days=int(match.group(1)))
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text).date()
    except ValueError as exc:
        raise ValidationError(
            tr(
                "Could not parse date: {value!r}. Use YYYY-MM-DD, DD.MM.YYYY or today/+7d.",
                value=value,
            )
        ) from exc


def parse_time(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    if not text or text.lower() in {"-", "none", "нет", "без времени"}:
        return None
    for fmt in ("%H:%M", "%H.%M"):
        try:
            parsed = datetime.strptime(text, fmt).time()
            return parsed.strftime("%H:%M")
        except ValueError:
            continue
    raise ValidationError(tr("Could not parse time: {value!r}. Use HH:MM.", value=value))


def parse_deadline(value: str | None, base: date | None = None) -> tuple[str | None, str | None]:
    if value is None:
        return None, None
    text = value.strip()
    if not text or text.lower() in {"-", "none", "нет", "без дедлайна"}:
        return None, None
    parsed_time: str | None = None
    match = re.fullmatch(
        r"(.+?)(?:[ T](\d{1,2}:\d{2}))?",
        text,
    )
    if match:
        text = match.group(1).strip()
        parsed_time = match.group(2)
    if base is not None and text.lower() in {"today", "сегодня"}:
        parsed_date = base
    elif base is not None and text.lower() in {"tomorrow", "завтра"}:
        parsed_date = base + timedelta(days=1)
    else:
        parsed_date = parse_date(text)
    return parsed_date.isoformat(), parse_time(parsed_time)


def validate_deadline_days(value: int | str | None) -> int | None:
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            value = int(text)
        except ValueError as exc:
            raise ValidationError(tr("Term must be a whole number of days.")) from exc
    days = int(value)
    if days < 0:
        raise ValidationError(tr("Term cannot be negative."))
    if days > 3650:
        raise ValidationError(tr("Term cannot exceed 3650 days."))
    return days


def deadline_days_label(days: int | None) -> str:
    if days is None:
        return tr("No term")
    return plural_days(days)


def compute_deadline_from_created(
    created_at: str,
    days: int,
    time_value: str | None = None,
) -> tuple[str, str | None]:
    days = validate_deadline_days(days)
    if days is None:
        raise ValidationError(tr("Term is required."))
    text = created_at.strip()
    try:
        created_date = datetime.fromisoformat(text).date()
    except ValueError:
        try:
            created_date = date.fromisoformat(text[:10])
        except ValueError as exc:
            raise ValidationError(tr("Could not determine the order creation date.")) from exc
    deadline = created_date + timedelta(days=days)
    return deadline.isoformat(), parse_time(time_value)


def parse_month(value: str) -> tuple[date, date]:
    text = value.strip()
    try:
        parsed = datetime.strptime(text, "%Y-%m")
    except ValueError as exc:
        raise ValidationError(tr("Month must use YYYY-MM format, e.g. 2026-11.")) from exc
    start = parsed.date().replace(day=1)
    if start.month == 12:
        end = date(start.year + 1, 1, 1)
    else:
        end = date(start.year, start.month + 1, 1)
    return start, end


def current_month() -> str:
    return date.today().strftime("%Y-%m")


def parse_payment_date(value: str | None) -> str:
    if not value:
        return date.today().isoformat()
    text = value.strip()
    if text.lower() in {"today", "сегодня"}:
        return date.today().isoformat()
    if text.lower() in {"tomorrow", "завтра"}:
        return (date.today() + timedelta(days=1)).isoformat()
    try:
        return parse_date(text).isoformat()
    except ValidationError:
        pass
    try:
        return datetime.fromisoformat(text).date().isoformat()
    except ValueError as exc:
        raise ValidationError(tr("Payment date must use YYYY-MM-DD format.")) from exc


def deadline_datetime(date_value: str | None, time_value: str | None = None) -> datetime | None:
    if not date_value:
        return None
    parsed_date = date.fromisoformat(date_value)
    if time_value:
        parsed_time = datetime.strptime(time_value, "%H:%M").time()
        return datetime.combine(parsed_date, parsed_time)
    return datetime.combine(parsed_date, datetime.min.time())


def format_deadline(date_value: str | None, time_value: str | None = None) -> str:
    if not date_value:
        return "—"
    parsed = date.fromisoformat(date_value)
    text = parsed.strftime("%d.%m.%Y" if get_locale() == "ru" else "%Y-%m-%d")
    if time_value:
        text += f" {time_value}"
    return text


def days_until(date_value: str | None) -> int | None:
    if not date_value:
        return None
    return (date.fromisoformat(date_value) - date.today()).days


def validate_contact(platform: str, handle: str, url: str | None = None) -> tuple[str, str | None]:
    platform = platform.strip().lower()
    if platform not in {"telegram", "discord"}:
        raise ValidationError(tr("Only Telegram and Discord are supported."))
    handle = handle.strip()
    if not handle:
        raise ValidationError(tr("Enter a username or URL."))
    if platform == "telegram":
        handle = handle.removeprefix("https://t.me/").removeprefix("http://t.me/")
        handle = handle.removeprefix("t.me/").removeprefix("@").strip("/")
        if not handle:
            raise ValidationError(tr("Enter a Telegram username."))
        if not url:
            url = f"https://t.me/{quote(handle)}"
    else:
        handle = handle.strip()
        if not url and handle.isdigit():
            url = f"https://discord.com/users/{handle}"
    if url:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValidationError(tr("URL must start with http:// or https://."))
    return handle, url


def parse_params(value: str | None) -> dict[str, str]:
    if not value:
        return {}
    params: dict[str, str] = {}
    for line in value.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValidationError(tr("Parameter must use key=value format: {line!r}", line=line))
        key, raw_value = line.split("=", 1)
        key = key.strip()
        if not key:
            raise ValidationError(tr("Parameter name cannot be empty."))
        params[key] = raw_value.strip()
    return params


def params_to_text(params: dict[str, str]) -> str:
    return "\n".join(f"{key}={value}" for key, value in params.items())


def validate_status(kind: str, status: str) -> str:
    from commtrack.models import allowed_statuses

    status = status.strip().lower()
    if status not in allowed_statuses(kind):
        allowed = ", ".join(allowed_statuses(kind))
        raise ValidationError(
            tr("Invalid status {status!r}. Available: {allowed}.", status=status, allowed=allowed)
        )
    return status


def normalize_params(params: dict[str, str] | None) -> dict[str, str]:
    if not params:
        return {}
    result: dict[str, str] = {}
    for key, value in params.items():
        key = str(key).strip()
        if not key:
            continue
        result[key] = str(value).strip()
    return result
