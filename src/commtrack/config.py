from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from commtrack.i18n import tr

APP_NAME = "commtrack"
DEFAULT_CURRENCY = "RUB"
DEFAULT_DUE_SOON_DAYS = 3
DEFAULT_DEADLINE_DAYS = 14
DEFAULT_THEME = "textual-dark"
DEFAULT_LANGUAGE = "auto"
SUPPORTED_LANGUAGES = ("auto", "en", "ru")

_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def _xdg_dir(env_name: str, fallback: str) -> Path:
    value = os.environ.get(env_name)
    if value:
        return Path(value).expanduser()
    return Path.home() / fallback


def data_dir() -> Path:
    override = os.environ.get("COMMTRACK_DATA_DIR")
    if override:
        return Path(override).expanduser()
    return _xdg_dir("XDG_DATA_HOME", ".local/share") / APP_NAME


def config_dir() -> Path:
    override = os.environ.get("COMMTRACK_CONFIG_DIR")
    if override:
        return Path(override).expanduser()
    return _xdg_dir("XDG_CONFIG_HOME", ".config") / APP_NAME


def default_db_path() -> Path:
    override = os.environ.get("COMMTRACK_DB")
    if override:
        return Path(override).expanduser()
    return data_dir() / f"{APP_NAME}.db"


def default_config_path() -> Path:
    override = os.environ.get("COMMTRACK_CONFIG")
    if override:
        return Path(override).expanduser()
    return config_dir() / "config.toml"


def backups_dir() -> Path:
    return data_dir() / "backups"


def _ensure_dir(path: Path, *, private: bool = False) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if private:
        try:
            path.chmod(0o700)
        except OSError:
            pass


def normalize_currency(value: str | None, fallback: str = DEFAULT_CURRENCY) -> str:
    if not value:
        return fallback
    normalized = value.strip().upper()
    if not _CURRENCY_RE.match(normalized):
        raise ValueError(
            tr(
                "Invalid currency code: {value!r}. Expected e.g. RUB or USD.",
                value=value,
            )
        )
    return normalized


@dataclass(slots=True)
class Config:
    default_currency: str = DEFAULT_CURRENCY
    due_soon_days: int = DEFAULT_DUE_SOON_DAYS
    default_deadline_days: int = DEFAULT_DEADLINE_DAYS
    theme: str = DEFAULT_THEME
    notifications: bool = True
    language: str = DEFAULT_LANGUAGE

    @classmethod
    def load(cls, path: Path | None = None) -> Config:
        path = path or default_config_path()
        if not path.exists():
            return cls()
        try:
            with path.open("rb") as handle:
                raw = tomllib.load(handle)
        except (OSError, tomllib.TOMLDecodeError):
            return cls()
        general = raw.get("general", {})
        if not isinstance(general, dict):
            general = {}
        try:
            currency = normalize_currency(str(general.get("default_currency", DEFAULT_CURRENCY)))
        except ValueError:
            currency = DEFAULT_CURRENCY
        try:
            due_soon_days = int(general.get("due_soon_days", DEFAULT_DUE_SOON_DAYS))
        except (TypeError, ValueError):
            due_soon_days = DEFAULT_DUE_SOON_DAYS
        due_soon_days = max(0, min(due_soon_days, 365))
        try:
            default_deadline_days = int(general.get("default_deadline_days", DEFAULT_DEADLINE_DAYS))
        except (TypeError, ValueError):
            default_deadline_days = DEFAULT_DEADLINE_DAYS
        default_deadline_days = max(0, min(default_deadline_days, 3650))
        theme = str(general.get("theme", DEFAULT_THEME)) or DEFAULT_THEME
        notifications = bool(general.get("notifications", True))
        language = str(general.get("language", DEFAULT_LANGUAGE)).strip().lower()
        if language not in SUPPORTED_LANGUAGES:
            language = DEFAULT_LANGUAGE
        return cls(
            default_currency=currency,
            due_soon_days=due_soon_days,
            default_deadline_days=default_deadline_days,
            theme=theme,
            notifications=notifications,
            language=language,
        )

    def save(self, path: Path | None = None) -> Path:
        path = path or default_config_path()
        _ensure_dir(path.parent, private=path.parent == config_dir())
        currency = normalize_currency(self.default_currency)
        language = self.language if self.language in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE
        content = (
            "[general]\n"
            f'default_currency = "{currency}"\n'
            f"due_soon_days = {max(0, min(int(self.due_soon_days), 365))}\n"
            f"default_deadline_days = {max(0, min(int(self.default_deadline_days), 3650))}\n"
            f'theme = "{self.theme}"\n'
            f"notifications = {'true' if self.notifications else 'false'}\n"
            f'language = "{language}"\n'
        )
        path.write_text(content, encoding="utf-8")
        try:
            path.chmod(0o600)
        except OSError:
            pass
        return path
