from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from urllib.parse import quote, urlparse

from commtrack.config import normalize_currency

DEADLINE_PRESETS: tuple[tuple[str, int], ...] = (
    ("1 день", 1),
    ("3 дня", 3),
    ("7 дней", 7),
    ("14 дней", 14),
    ("30 дней", 30),
    ("60 дней", 60),
    ("90 дней", 90),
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
    """Пользовательская ошибка валидации."""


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
        raise ValidationError("Сумма не указана.")
    for token in (currency, "₽", "$", "€", "£", "¥", "руб.", "руб", "р."):
        text = text.replace(token, " ")
    text = text.replace("\u00a0", " ").replace("\u202f", " ").replace(" ", "")
    if not text:
        raise ValidationError("Сумма не указана.")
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
        raise ValidationError(f"Не удалось разобрать сумму: {value!r}") from exc
    if amount < 0:
        raise ValidationError("Сумма не может быть отрицательной.")
    quantum = Decimal(1).scaleb(-exponent)
    try:
        amount = amount.quantize(quantum, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValidationError(f"Не удалось разобрать сумму: {value!r}") from exc
    return int(amount.scaleb(exponent))


def format_money(minor: int | None, currency: str) -> str:
    currency = normalize_currency(currency)
    exponent = currency_exponent(currency)
    value = Decimal(int(minor or 0)).scaleb(-exponent)
    rendered = f"{value:,.{exponent}f}"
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
        raise ValidationError("Дата не указана.")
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
            f"Не удалось разобрать дату: {value!r}. "
            "Используйте YYYY-MM-DD, DD.MM.YYYY или today/+7d."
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
    raise ValidationError(f"Не удалось разобрать время: {value!r}. Используйте HH:MM.")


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
            raise ValidationError("Срок должен быть целым числом дней.") from exc
    days = int(value)
    if days < 0:
        raise ValidationError("Срок не может быть отрицательным.")
    if days > 3650:
        raise ValidationError("Срок не может быть больше 3650 дней.")
    return days


def deadline_days_label(days: int | None) -> str:
    if days is None:
        return "без срока"
    value = abs(int(days))
    if value % 10 == 1 and value % 100 != 11:
        word = "день"
    elif 2 <= value % 10 <= 4 and not 12 <= value % 100 <= 14:
        word = "дня"
    else:
        word = "дней"
    return f"{days} {word}"


def compute_deadline_from_created(
    created_at: str,
    days: int,
    time_value: str | None = None,
) -> tuple[str, str | None]:
    days = validate_deadline_days(days)
    if days is None:
        raise ValidationError("Срок не указан.")
    text = created_at.strip()
    try:
        created_date = datetime.fromisoformat(text).date()
    except ValueError:
        try:
            created_date = date.fromisoformat(text[:10])
        except ValueError as exc:
            raise ValidationError("Не удалось определить дату создания заказа.") from exc
    deadline = created_date + timedelta(days=days)
    return deadline.isoformat(), parse_time(time_value)


def parse_month(value: str) -> tuple[date, date]:
    text = value.strip()
    try:
        parsed = datetime.strptime(text, "%Y-%m")
    except ValueError as exc:
        raise ValidationError("Месяц должен быть в формате YYYY-MM, например 2026-11.") from exc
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
        raise ValidationError("Дата оплаты должна быть в формате YYYY-MM-DD.") from exc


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
    text = parsed.strftime("%d.%m.%Y")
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
        raise ValidationError("Поддерживаются только Telegram и Discord.")
    handle = handle.strip()
    if not handle:
        raise ValidationError("Укажите username или ссылку.")
    if platform == "telegram":
        handle = handle.removeprefix("https://t.me/").removeprefix("http://t.me/")
        handle = handle.removeprefix("t.me/").removeprefix("@").strip("/")
        if not handle:
            raise ValidationError("Укажите Telegram username.")
        if not url:
            url = f"https://t.me/{quote(handle)}"
    else:
        handle = handle.strip()
        if not url and handle.isdigit():
            url = f"https://discord.com/users/{handle}"
    if url:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValidationError("Ссылка должна начинаться с http:// или https://.")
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
            raise ValidationError(f"Параметр должен быть в формате key=value: {line!r}")
        key, raw_value = line.split("=", 1)
        key = key.strip()
        if not key:
            raise ValidationError("Название параметра не может быть пустым.")
        params[key] = raw_value.strip()
    return params


def params_to_text(params: dict[str, str]) -> str:
    return "\n".join(f"{key}={value}" for key, value in params.items())


def validate_status(kind: str, status: str) -> str:
    from commtrack.models import allowed_statuses

    status = status.strip().lower()
    if status not in allowed_statuses(kind):
        allowed = ", ".join(allowed_statuses(kind))
        raise ValidationError(f"Недопустимый статус {status!r}. Доступны: {allowed}.")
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
