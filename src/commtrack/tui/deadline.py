from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Input, Select, Static

from commtrack.i18n import tr
from commtrack.validation import (
    DEADLINE_PRESETS,
    ValidationError,
    compute_deadline_from_created,
    deadline_days_label,
    format_deadline,
    parse_deadline,
    parse_time,
    validate_deadline_days,
)


def mode_options() -> list[tuple[str, str]]:
    return [
        (tr("Deadline from creation"), "relative"),
        (tr("Exact date"), "absolute"),
        (tr("No deadline"), "none"),
    ]


def preset_options() -> list[tuple[str, str]]:
    return [(tr(label), str(days)) for label, days in DEADLINE_PRESETS] + [
        (tr("Custom term"), "custom")
    ]


@dataclass(slots=True)
class DeadlineValue:
    mode: str
    days: int | None = None
    date: str | None = None
    time: str | None = None


def deadline_kwargs(value: DeadlineValue) -> dict[str, int | str | None]:
    if value.mode == "relative":
        return {
            "deadline_days": value.days,
            "deadline_date": None,
            "deadline_time": value.time,
        }
    if value.mode == "absolute":
        return {
            "deadline_days": None,
            "deadline_date": value.date,
            "deadline_time": value.time,
        }
    return {"deadline_days": None, "deadline_date": None, "deadline_time": None}


class DeadlineEditor(Vertical):
    """Reusable deadline mode/preset/date editor."""

    def __init__(
        self,
        *,
        created_at: str | None = None,
        deadline_days: int | None = None,
        deadline_date: str | None = None,
        deadline_time: str | None = None,
        default_days: int = 14,
        default_mode: str = "relative",
        id: str | None = None,
    ) -> None:
        super().__init__(id=id, classes="deadline-editor")
        self.created_at = created_at or date.today().isoformat()
        self.initial_days = deadline_days
        self.initial_date = deadline_date
        self.initial_time = deadline_time
        self.default_days = max(0, int(default_days))
        if deadline_days is not None:
            self.initial_mode = "relative"
        elif deadline_date:
            self.initial_mode = "absolute"
        else:
            self.initial_mode = default_mode
        preset_days = deadline_days
        if preset_days is None and self.initial_mode == "relative":
            preset_days = self.default_days
        self.initial_preset = self._preset_for_days(preset_days)
        self.initial_custom = self._custom_for_days(preset_days)

    @staticmethod
    def _preset_for_days(days: int | None) -> str:
        if days is not None:
            value = str(days)
            if any(days == preset_days for _, preset_days in DEADLINE_PRESETS):
                return value
            return "custom"
        return "custom"

    @staticmethod
    def _custom_for_days(days: int | None) -> str:
        if days is None:
            return ""
        if any(days == preset_days for _, preset_days in DEADLINE_PRESETS):
            return ""
        return str(days)

    def compose(self) -> ComposeResult:
        yield Select(mode_options(), id="deadline-mode", value=self.initial_mode, allow_blank=False)
        with Horizontal(classes="deadline-row", id="deadline-relative-row"):
            yield Select(
                preset_options(),
                id="deadline-preset",
                value=self.initial_preset,
                allow_blank=False,
            )
            yield Input(
                self.initial_custom,
                id="deadline-days",
                type="integer",
                placeholder=tr("Days"),
            )
            yield Input(
                self.initial_time or "",
                id="deadline-relative-time",
                placeholder=tr("Time"),
            )
        with Horizontal(classes="deadline-row", id="deadline-absolute-row"):
            yield Input(
                self.initial_date or "",
                id="deadline-date",
                placeholder="2026-12-05",
            )
            yield Input(
                self.initial_time or "",
                id="deadline-absolute-time",
                placeholder="18:00",
            )
        yield Static(id="deadline-preview", classes="deadline-preview")

    def on_mount(self) -> None:
        self._sync_mode()
        self._sync_preset()

    def on_select_changed(self, event: Select.Changed) -> None:
        if not self.is_mounted:
            return
        if event.select.id == "deadline-mode":
            self._sync_mode()
        elif event.select.id == "deadline-preset":
            self._sync_preset()

    def on_input_changed(self, event: Input.Changed) -> None:
        if not self.is_mounted:
            return
        if event.input.id in {
            "deadline-days",
            "deadline-relative-time",
            "deadline-date",
            "deadline-absolute-time",
        }:
            self._update_preview()

    def set_visible(
        self,
        visible: bool,
        *,
        activate_relative: bool = False,
        reset: bool = False,
    ) -> None:
        if reset:
            mode = self.query_one("#deadline-mode", Select)
            mode.value = "none"
            self._sync_mode()
        self.display = visible
        if visible and activate_relative:
            mode = self.query_one("#deadline-mode", Select)
            if mode.value == "none":
                mode.value = "relative"
                self._sync_mode()
        if visible:
            self._update_preview()

    def _mode(self) -> str:
        value = self.query_one("#deadline-mode", Select).value
        return str(value) if value else "none"

    def _sync_mode(self) -> None:
        mode = self._mode()
        self.query_one("#deadline-relative-row", Horizontal).display = mode == "relative"
        self.query_one("#deadline-absolute-row", Horizontal).display = mode == "absolute"
        self._update_preview()

    def _sync_preset(self) -> None:
        preset = self.query_one("#deadline-preset", Select).value
        custom = str(preset) == "custom"
        self.query_one("#deadline-days", Input).display = custom
        self._update_preview()

    def _days(self) -> int | None:
        preset = str(self.query_one("#deadline-preset", Select).value or "")
        if preset and preset != "custom":
            try:
                return int(preset)
            except ValueError:
                return None
        text = self.query_one("#deadline-days", Input).value.strip()
        if not text:
            return self.default_days
        try:
            return int(text)
        except ValueError:
            return None

    def _relative_time(self) -> str | None:
        return parse_time(self.query_one("#deadline-relative-time", Input).value or None)

    def _absolute_values(self) -> tuple[str | None, str | None]:
        date_text = self.query_one("#deadline-date", Input).value.strip()
        time_text = self.query_one("#deadline-absolute-time", Input).value or None
        if not date_text:
            return None, parse_time(time_text)
        return parse_deadline(f"{date_text} {time_text}" if time_text else date_text)

    def _update_preview(self) -> None:
        mode = self._mode()
        preview = self.query_one("#deadline-preview", Static)
        if mode == "none":
            preview.update(Text(tr("No deadline"), style="dim"))
            return
        if mode == "relative":
            days = self._days()
            if days is None:
                preview.update(Text(tr("Enter a whole number of days"), style="red"))
                return
            try:
                time_value = self._relative_time()
                deadline_date, deadline_time = compute_deadline_from_created(
                    self.created_at, days, time_value
                )
            except ValidationError as exc:
                preview.update(Text(str(exc), style="red"))
                return
            text = tr("Deadline: {value}", value=format_deadline(deadline_date, deadline_time))
            if date.fromisoformat(deadline_date) < date.today():
                preview.update(Text(f"{text} · {tr('already in the past')}", style="red"))
            else:
                preview.update(
                    Text(f"{text} · {tr('{days} from creation', days=deadline_days_label(days))}")
                )
            return
        try:
            deadline_date, deadline_time = self._absolute_values()
        except ValidationError as exc:
            preview.update(Text(str(exc), style="red"))
            return
        if not deadline_date:
            preview.update(Text(tr("Enter a date"), style="red"))
            return
        text = tr("Deadline: {value}", value=format_deadline(deadline_date, deadline_time))
        if date.fromisoformat(deadline_date) < date.today():
            preview.update(Text(f"{text} · {tr('already in the past')}", style="red"))
        else:
            preview.update(Text(text))

    def get_value(self) -> DeadlineValue:
        mode = self._mode()
        if mode == "none":
            return DeadlineValue(mode="none")
        if mode == "relative":
            days = self._days()
            if days is None:
                raise ValidationError(tr("Enter a whole number of days."))
            days = validate_deadline_days(days)
            time_value = self._relative_time()
            return DeadlineValue(mode="relative", days=days, time=time_value)
        date_value, time_value = self._absolute_values()
        if not date_value:
            raise ValidationError(tr("Enter the deadline date."))
        return DeadlineValue(mode="absolute", date=date_value, time=time_value)
