from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Select, Static, TextArea

from commtrack.models import Contact, Order, Payment, YchProject
from commtrack.services import CommTrack
from commtrack.tui.deadline import DeadlineEditor, DeadlineValue, deadline_kwargs
from commtrack.tui.helpers import (
    client_options,
    method_options,
    platform_options,
    project_status_options,
    status_options,
)
from commtrack.validation import (
    ValidationError,
    format_money_plain,
    normalize_currency,
    params_to_text,
    parse_money,
    parse_params,
    parse_payment_date,
    validate_contact,
)


def select_int(value) -> int | None:
    if value in (None, Select.NULL, Select.BLANK, 0, "0", ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def select_str(value, default: str = "") -> str:
    if value in (None, Select.NULL, Select.BLANK, ""):
        return default
    return str(value)


class FormScreen(ModalScreen[bool | int | None]):
    BINDINGS = [Binding("escape", "cancel", "Отмена", priority=True)]

    def __init__(self, title: str) -> None:
        super().__init__()
        self.form_title = title

    @property
    def service(self) -> CommTrack:
        return self.app.service  # type: ignore[attr-defined]

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal-container"):
            yield Static(self.form_title, classes="modal-title")
            with VerticalScroll(classes="form-scroll"):
                yield from self.compose_fields()
                yield Static("", id="form-error", classes="error")
            with Horizontal(classes="form-actions"):
                yield Button("Сохранить", id="save", variant="primary")
                yield Button("Отмена", id="cancel")

    def compose_fields(self) -> ComposeResult:
        yield from ()

    def on_mount(self) -> None:
        for widget in self.query(Input):
            widget.focus()
            break

    def show_error(self, message: str) -> None:
        self.query_one("#form-error", Static).update(message)

    def save(self) -> None:
        raise NotImplementedError

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "save":
            try:
                self.save()
            except (
                ValidationError,
                LookupError,
                ValueError,
                OSError,
                sqlite3.IntegrityError,
            ) as exc:
                self.show_error(str(exc))
        elif event.button.id == "cancel":
            self.dismiss(False)

    def action_cancel(self) -> None:
        self.dismiss(False)


class NewClientScreen(FormScreen):
    def __init__(self) -> None:
        super().__init__("Новый заказчик")

    def compose_fields(self) -> ComposeResult:
        with Grid(classes="form-grid"):
            yield Label("Имя")
            yield Input(id="name", placeholder="Имя или ник")
            yield Label("Telegram")
            with Vertical():
                yield Input(id="telegram", placeholder="@username")
                yield Static("", id="telegram-preview", classes="hint")
            yield Label("Discord")
            with Vertical():
                yield Input(id="discord", placeholder="username или ID")
                yield Static("", id="discord-preview", classes="hint")
            yield Label("Заметка")
            yield TextArea(id="notes")

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id not in {"telegram", "discord"}:
            return
        if event.input.id == "telegram":
            preview = self.query_one("#telegram-preview", Static)
            value = event.value.strip()
            if not value:
                preview.update("")
                return
            try:
                _, url = validate_contact("telegram", value)
            except ValidationError:
                preview.update("Некорректный Telegram username.")
            else:
                preview.update(url or "")
            return
        preview = self.query_one("#discord-preview", Static)
        value = event.value.strip()
        if not value:
            preview.update("")
            return
        try:
            _, url = validate_contact("discord", value)
        except ValidationError:
            preview.update("Некорректный Discord username или ID.")
        else:
            preview.update(url or "Username будет скопирован.")

    def save(self) -> None:
        name = self.query_one("#name", Input).value.strip()
        if not name:
            raise ValidationError("Укажите имя заказчика.")
        telegram = self.query_one("#telegram", Input).value.strip()
        discord = self.query_one("#discord", Input).value.strip()
        notes = self.query_one("#notes", TextArea).text.strip()
        contacts: list[dict[str, object]] = []
        if telegram:
            contacts.append({"platform": "telegram", "handle": telegram, "is_primary": True})
        if discord:
            contacts.append({"platform": "discord", "handle": discord, "is_primary": not telegram})
        client = self.service.add_client(name, notes=notes, contacts=contacts)
        self.dismiss(client.id)


class ClientPicker(Horizontal):
    def __init__(
        self,
        service: CommTrack,
        selected_id: int | None = None,
        *,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id, classes="client-picker")
        self.service = service
        self.selected_id = selected_id or 0

    def _options(self) -> list[tuple[str, int]]:
        options = client_options(self.service)
        if self.selected_id and all(value != self.selected_id for _, value in options):
            client = self.service.get_client(self.selected_id)
            options.append((f"#{client.id} · {client.name} (архив)", client.id))
        return options

    def compose(self) -> ComposeResult:
        yield Select(
            self._options(),
            id="client",
            value=self.selected_id or 0,
            allow_blank=False,
        )
        yield Button("+ Новый", id="new-client", variant="success", compact=True)

    @property
    def client_id(self) -> int | None:
        return select_int(self.query_one("#client", Select).value)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "new-client":
            self.app.push_screen(NewClientScreen(), self._after_create)

    def _after_create(self, client_id: int | bool | None) -> None:
        if not client_id:
            return
        client_id = int(client_id)
        self.selected_id = client_id
        options = self._options()
        new_option = next((option for option in options if option[1] == client_id), None)
        if new_option is not None:
            options.remove(new_option)
            options.insert(0, new_option)
        select = self.query_one("#client", Select)
        select.set_options(options)
        select.value = client_id
        self.notify("Заказчик создан и выбран.", title="COMMTRACK")


class CommissionFormScreen(FormScreen):
    def __init__(self, order: Order | None = None) -> None:
        super().__init__("Изменить коммишку" if order else "Новая коммишка")
        self.order = order

    def compose_fields(self) -> ComposeResult:
        order = self.order
        service = self.service
        client_id = (order.client_id if order else None) or 0
        status = order.status if order else "inquiry"
        currency = order.currency if order else service.config.default_currency
        price = format_money_plain(order.price_minor, order.currency) if order else ""
        with Grid(classes="form-grid"):
            yield Label("Название")
            yield Input(
                order.title if order else "",
                id="title",
                placeholder="Например, портрет персонажа",
            )
            yield Label("Заказчик")
            yield ClientPicker(service, selected_id=client_id)
            yield Label("Цена")
            yield Input(price, id="price", placeholder="5000 или 5000,50")
            yield Label("Валюта")
            yield Input(currency, id="currency", placeholder="RUB")
            yield Label("Дедлайн")
            yield DeadlineEditor(
                created_at=order.created_at if order else None,
                deadline_days=order.deadline_days if order else None,
                deadline_date=order.deadline_date if order else None,
                deadline_time=order.deadline_time if order else None,
                default_days=service.config.default_deadline_days,
                default_mode="none" if order else "relative",
                id="deadline-editor",
            )
            yield Label("Статус")
            yield Select(status_options("commission"), id="status", value=status, allow_blank=False)
            yield Label("Описание")
            yield TextArea(order.description if order else "", id="description")
            yield Label("Параметры")
            yield TextArea(
                params_to_text(order.params) if order else "",
                id="params",
                placeholder="размер=A4\nNSFW=нет\nправки=2",
            )
            yield Label("Заметки")
            yield TextArea(order.notes if order else "", id="notes")

    def save(self) -> None:
        title = self.query_one("#title", Input).value.strip()
        if not title:
            raise ValidationError("Укажите название заказа.")
        currency = normalize_currency(
            self.query_one("#currency", Input).value.strip() or self.service.config.default_currency
        )
        price_minor = parse_money(self.query_one("#price", Input).value or "0", currency)
        deadline = deadline_kwargs(self.query_one("#deadline-editor", DeadlineEditor).get_value())
        client_id = select_int(self.query_one("#client", Select).value)
        status = select_str(self.query_one("#status", Select).value, "inquiry")
        description = self.query_one("#description", TextArea).text.strip()
        params = parse_params(self.query_one("#params", TextArea).text)
        notes = self.query_one("#notes", TextArea).text.strip()
        if self.order:
            self.service.update_order(
                self.order.id,
                title=title,
                client_id=client_id,
                price_minor=price_minor,
                currency=currency,
                status=status,
                description=description,
                params=params,
                notes=notes,
                **deadline,
            )
        else:
            self.service.add_commission(
                title,
                client_id=client_id,
                price_minor=price_minor,
                currency=currency,
                status=status,
                description=description,
                params=params,
                notes=notes,
                **deadline,
            )
        self.dismiss(True)


class YchProjectFormScreen(FormScreen):
    def __init__(self, project: YchProject | None = None) -> None:
        super().__init__("Изменить YCH-проект" if project else "Новый YCH-проект")
        self.project = project

    def compose_fields(self) -> ComposeResult:
        project = self.project
        service = self.service
        currency = project.currency if project else service.config.default_currency
        price = format_money_plain(project.base_price_minor, project.currency) if project else ""
        with Grid(classes="form-grid"):
            yield Label("Название")
            yield Input(
                project.title if project else "",
                id="title",
                placeholder="Например, YCH Autumn",
            )
            yield Label("Базовая цена")
            yield Input(price, id="price", placeholder="3000")
            yield Label("Валюта")
            yield Input(currency, id="currency", placeholder="RUB")
            yield Label("Слотов")
            yield Input(str(project.slots_total) if project else "0", id="slots", type="integer")
            yield Label("Статус")
            yield Select(
                project_status_options(),
                id="status",
                value=project.status if project else "open",
                allow_blank=False,
            )
            yield Label("Описание")
            yield TextArea(project.description if project else "", id="description")
            if project is None:
                yield Label("")
                yield Checkbox("Создать слоты сразу", value=True, id="auto_slots")

    def save(self) -> None:
        title = self.query_one("#title", Input).value.strip()
        if not title:
            raise ValidationError("Укажите название YCH-проекта.")
        currency = normalize_currency(
            self.query_one("#currency", Input).value.strip() or self.service.config.default_currency
        )
        price_minor = parse_money(self.query_one("#price", Input).value or "0", currency)
        slots_text = self.query_one("#slots", Input).value.strip() or "0"
        try:
            slots_total = int(slots_text)
        except ValueError as exc:
            raise ValidationError("Количество слотов должно быть числом.") from exc
        if slots_total < 0:
            raise ValidationError("Количество слотов не может быть отрицательным.")
        status = select_str(self.query_one("#status", Select).value, "open")
        description = self.query_one("#description", TextArea).text.strip()
        if self.project:
            self.service.update_ych_project(
                self.project.id,
                title=title,
                base_price_minor=price_minor,
                currency=currency,
                slots_total=slots_total,
                description=description,
                status=status,
            )
        else:
            auto_slots = self.query_one("#auto_slots", Checkbox).value
            self.service.add_ych_project(
                title,
                base_price_minor=price_minor,
                currency=currency,
                slots_total=slots_total,
                description=description,
                status=status,
                auto_create_slots=auto_slots and slots_total > 0,
            )
        self.dismiss(True)


class YchSlotFormScreen(FormScreen):
    def __init__(self, project_id: int, order: Order | None = None) -> None:
        super().__init__("Изменить слот" if order else "Новый слот")
        self.project_id = project_id
        self.order = order

    def compose_fields(self) -> ComposeResult:
        order = self.order
        service = self.service
        project = service.get_ych_project(order.ych_project_id if order else self.project_id)
        client_id = (order.client_id if order else None) or 0
        status = order.status if order else ("reserved" if client_id else "open")
        price = (
            format_money_plain(order.price_minor, order.currency)
            if order
            else format_money_plain(project.base_price_minor, project.currency)
        )
        with Grid(classes="form-grid"):
            yield Label("Номер слота")
            yield Input(
                str(order.slot_number) if order else "",
                id="slot",
                type="integer",
                placeholder="Следующий",
            )
            yield Label("Название")
            yield Input(
                order.title if order else "",
                id="title",
                placeholder=f"{project.title} — слот N",
            )
            yield Label("Заказчик")
            yield ClientPicker(service, selected_id=client_id)
            yield Label("Цена")
            yield Input(price, id="price")
            yield Label("Валюта")
            yield Input(project.currency, id="currency", disabled=True)
            yield Label("Дедлайн")
            with Vertical(id="slot-deadline-wrap"):
                yield DeadlineEditor(
                    created_at=order.created_at if order else None,
                    deadline_days=order.deadline_days if order else None,
                    deadline_date=order.deadline_date if order else None,
                    deadline_time=order.deadline_time if order else None,
                    default_days=service.config.default_deadline_days,
                    default_mode="none" if order else "relative",
                    id="slot-deadline-editor",
                )
                yield Static(
                    "Дедлайн появится после бронирования.",
                    id="slot-deadline-hint",
                    classes="hint",
                )
            yield Label("Статус")
            yield Select(status_options("ych"), id="status", value=status, allow_blank=False)
            yield Label("Описание")
            yield TextArea(order.description if order else "", id="description")
            yield Label("Параметры")
            yield TextArea(params_to_text(order.params) if order else "", id="params")
            yield Label("Заметки")
            yield TextArea(order.notes if order else "", id="notes")

    def on_mount(self) -> None:
        super().on_mount()
        self._last_status: str | None = None
        self._sync_deadline_visibility()

    def _sync_deadline_visibility(self) -> None:
        if not self.is_mounted:
            return
        status = select_str(self.query_one("#status", Select).value, "open")
        editor = self.query_one("#slot-deadline-editor", DeadlineEditor)
        hint = self.query_one("#slot-deadline-hint", Static)
        if status == "open":
            editor.set_visible(False, reset=True)
            hint.display = True
        else:
            editor.set_visible(
                True,
                activate_relative=getattr(self, "_last_status", None) == "open",
            )
            hint.display = False
        self._last_status = status

    def on_select_changed(self, event: Select.Changed) -> None:
        if not self.is_mounted:
            return
        if event.select.id == "client":
            status = self.query_one("#status", Select)
            client_id = select_int(event.value)
            if client_id and status.value == "open":
                status.value = "reserved"
            elif not client_id and status.value == "reserved":
                status.value = "open"
            self._sync_deadline_visibility()
        elif event.select.id == "status":
            self._sync_deadline_visibility()

    def save(self) -> None:
        project = self.service.get_ych_project(
            self.order.ych_project_id if self.order else self.project_id
        )
        slot_text = self.query_one("#slot", Input).value.strip()
        slot_number: int | None = None
        if slot_text:
            try:
                slot_number = int(slot_text)
            except ValueError as exc:
                raise ValidationError("Номер слота должен быть числом.") from exc
        title = self.query_one("#title", Input).value.strip()
        price_minor = parse_money(self.query_one("#price", Input).value or "0", project.currency)
        client_id = select_int(self.query_one("#client", Select).value)
        status = select_str(
            self.query_one("#status", Select).value,
            "reserved" if client_id else "open",
        )
        deadline_value_obj = DeadlineValue(mode="none")
        if status != "open":
            deadline_value_obj = self.query_one("#slot-deadline-editor", DeadlineEditor).get_value()
        deadline = deadline_kwargs(deadline_value_obj)
        description = self.query_one("#description", TextArea).text.strip()
        params = parse_params(self.query_one("#params", TextArea).text)
        notes = self.query_one("#notes", TextArea).text.strip()
        if self.order:
            updates: dict[str, object] = {
                "title": title or self.order.title,
                "slot_number": slot_number,
                "client_id": client_id,
                "price_minor": price_minor,
                "status": status,
                "description": description,
                "params": params,
                "notes": notes,
            }
            if status != "open":
                updates.update(deadline)
            self.service.update_order(self.order.id, **updates)
        else:
            self.service.add_ych_slot(
                project.id,
                slot_number=slot_number,
                client_id=client_id,
                title=title or None,
                price_minor=price_minor,
                status=status,
                description=description,
                params=params,
                notes=notes,
                deadline_explicit=deadline_value_obj.mode == "none",
                **deadline,
            )
        self.dismiss(True)


class ClientFormScreen(FormScreen):
    def __init__(self, client_id: int | None = None, name: str = "", notes: str = "") -> None:
        super().__init__("Изменить заказчика" if client_id else "Новый заказчик")
        self.client_id = client_id
        self.initial_name = name
        self.initial_notes = notes

    def compose_fields(self) -> ComposeResult:
        with Grid(classes="form-grid"):
            yield Label("Имя")
            yield Input(self.initial_name, id="name", placeholder="Имя или ник")
            yield Label("Заметки")
            yield TextArea(self.initial_notes, id="notes")

    def save(self) -> None:
        name = self.query_one("#name", Input).value.strip()
        if not name:
            raise ValidationError("Укажите имя заказчика.")
        notes = self.query_one("#notes", TextArea).text.strip()
        if self.client_id:
            self.service.update_client(self.client_id, name=name, notes=notes)
        else:
            self.service.add_client(name, notes=notes)
        self.dismiss(True)


class ContactFormScreen(FormScreen):
    def __init__(self, client_id: int, contact: Contact | None = None) -> None:
        super().__init__("Изменить контакт" if contact else "Новый контакт")
        self.client_id = client_id
        self.contact = contact

    def compose_fields(self) -> ComposeResult:
        contact = self.contact
        with Grid(classes="form-grid"):
            yield Label("Платформа")
            yield Select(
                platform_options(),
                id="platform",
                value=contact.platform if contact else "telegram",
                allow_blank=False,
            )
            yield Label("Username / ID")
            yield Input(
                contact.handle if contact else "",
                id="handle",
                placeholder="alice или 123456789",
            )
            yield Label("Ссылка")
            contact_url = contact.url if contact and contact.url else ""
            yield Input(contact_url, id="url", placeholder="Необязательно")
            yield Label("Основной")
            yield Checkbox(
                "Показывать первым",
                value=contact.is_primary if contact else False,
                id="primary",
            )
            yield Label("Заметка")
            yield Input(contact.note if contact else "", id="note")

    def save(self) -> None:
        platform = select_str(self.query_one("#platform", Select).value, "telegram")
        handle = self.query_one("#handle", Input).value.strip()
        url = self.query_one("#url", Input).value.strip() or None
        primary = self.query_one("#primary", Checkbox).value
        note = self.query_one("#note", Input).value.strip()
        if self.contact:
            self.service.update_contact(
                self.contact.id,
                platform=platform,
                handle=handle,
                url=url,
                is_primary=primary,
                note=note,
            )
        else:
            self.service.add_contact(
                self.client_id,
                platform,
                handle,
                url=url,
                is_primary=primary,
                note=note,
            )
        self.dismiss(True)


class PaymentFormScreen(FormScreen):
    def __init__(self, order: Order, payment: Payment | None = None) -> None:
        super().__init__("Изменить оплату" if payment else "Новая оплата")
        self.order = order
        self.payment = payment

    def compose_fields(self) -> ComposeResult:
        payment = self.payment
        amount = format_money_plain(payment.amount_minor, payment.currency) if payment else ""
        with Grid(classes="form-grid"):
            yield Label("Сумма")
            yield Input(amount, id="amount", placeholder="2500")
            yield Label("Валюта")
            yield Input(self.order.currency, id="currency", disabled=True)
            yield Label("Дата")
            yield Input(payment.paid_at if payment else date.today().isoformat(), id="paid_at")
            yield Label("Способ")
            yield Select(
                method_options(),
                id="method",
                value=payment.method if payment else "other",
                allow_blank=False,
            )
            yield Label("Заметка")
            yield Input(payment.note if payment else "", id="note")

    def save(self) -> None:
        amount_minor = parse_money(
            self.query_one("#amount", Input).value or "0", self.order.currency
        )
        paid_at = parse_payment_date(self.query_one("#paid_at", Input).value)
        method = select_str(self.query_one("#method", Select).value, "other")
        note = self.query_one("#note", Input).value.strip()
        if self.payment:
            self.service.update_payment(
                self.payment.id,
                amount_minor=amount_minor,
                paid_at=paid_at,
                method=method,
                note=note,
            )
        else:
            self.service.add_payment(
                self.order.id,
                amount_minor,
                paid_at=paid_at,
                method=method,
                note=note,
            )
        self.dismiss(True)


class StatusFormScreen(FormScreen):
    def __init__(self, order: Order) -> None:
        super().__init__(f"Статус заказа #{order.id}")
        self.order = order

    def compose_fields(self) -> ComposeResult:
        with Grid(classes="form-grid"):
            yield Label("Статус")
            yield Select(
                status_options(self.order.kind),
                id="status",
                value=self.order.status,
                allow_blank=False,
            )

    def save(self) -> None:
        status = select_str(self.query_one("#status", Select).value, self.order.status)
        self.service.set_status(self.order.id, status)
        self.dismiss(True)


class DeadlineFormScreen(FormScreen):
    def __init__(self, order: Order) -> None:
        super().__init__(f"Дедлайн заказа #{order.id}")
        self.order = order

    def compose_fields(self) -> ComposeResult:
        with Grid(classes="form-grid"):
            yield Label("Дедлайн")
            yield DeadlineEditor(
                created_at=self.order.created_at,
                deadline_days=self.order.deadline_days,
                deadline_date=self.order.deadline_date,
                deadline_time=self.order.deadline_time,
                default_days=self.service.config.default_deadline_days,
                default_mode="none",
                id="deadline-editor",
            )
        if self.order.status == "open":
            yield Static(
                "Сначала забронируйте слот — у свободного слота дедлайна нет.",
                classes="hint",
            )

    def save(self) -> None:
        if self.order.status == "open":
            raise ValidationError("Сначала забронируйте слот.")
        value = self.query_one("#deadline-editor", DeadlineEditor).get_value()
        self.service.update_order(self.order.id, **deadline_kwargs(value))
        self.dismiss(True)


class ConfirmScreen(ModalScreen[bool]):
    BINDINGS = [Binding("escape", "cancel", "Отмена", priority=True)]

    def __init__(self, message: str, confirm_label: str = "Да") -> None:
        super().__init__()
        self.message = message
        self.confirm_label = confirm_label

    def compose(self) -> ComposeResult:
        with VerticalScroll(classes="modal-container small"):
            yield Static("Подтверждение", classes="modal-title")
            yield Static(self.message, classes="confirm-text")
            with Horizontal(classes="form-actions"):
                yield Button(self.confirm_label, id="confirm", variant="error")
                yield Button("Отмена", id="cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "confirm":
            self.dismiss(True)
        else:
            self.dismiss(False)

    def action_cancel(self) -> None:
        self.dismiss(False)


class ExportFormScreen(FormScreen):
    def __init__(self) -> None:
        super().__init__("Экспорт данных")

    def compose_fields(self) -> ComposeResult:
        default_json = Path.home() / f"commtrack-export-{date.today():%Y%m%d}.json"
        with Grid(classes="form-grid"):
            yield Label("Формат")
            yield Select(
                [("JSON — полный экспорт", "json"), ("CSV — заказы и оплаты", "csv")],
                id="format",
                value="json",
                allow_blank=False,
            )
            yield Label("Путь")
            yield Input(str(default_json), id="output")
        yield Static(
            "Для CSV можно указать папку — будут созданы orders.csv и payments.csv.",
            classes="hint",
        )

    def save(self) -> None:
        fmt = select_str(self.query_one("#format", Select).value, "json")
        output = self.query_one("#output", Input).value.strip()
        if not output:
            raise ValidationError("Укажите путь для экспорта.")
        path = Path(output).expanduser()
        if fmt == "json":
            self.service.export_json(path)
        else:
            self.service.export_csv(path)
        self.dismiss(True)


class SettingsFormScreen(FormScreen):
    def __init__(self) -> None:
        super().__init__("Настройки")

    def compose_fields(self) -> ComposeResult:
        config = self.app.config  # type: ignore[attr-defined]
        themes = sorted(getattr(self.app, "available_themes", {}))
        if not themes:
            themes = ["textual-dark", "textual-light"]
        with Grid(classes="form-grid"):
            yield Label("Валюта")
            yield Input(config.default_currency, id="currency")
            yield Label("Дней до дедлайна")
            yield Input(str(config.due_soon_days), id="due_days", type="integer")
            yield Label("Срок по умолчанию")
            yield Input(
                str(config.default_deadline_days),
                id="default_deadline_days",
                type="integer",
            )
            yield Label("Тема")
            yield Select(
                [(theme, theme) for theme in themes],
                id="theme",
                value=config.theme if config.theme in themes else themes[0],
                allow_blank=False,
            )
            yield Label("Уведомления")
            yield Checkbox("Показывать напоминания", value=config.notifications, id="notifications")

    def save(self) -> None:
        config = self.app.config  # type: ignore[attr-defined]
        config.default_currency = normalize_currency(
            self.query_one("#currency", Input).value.strip()
        )
        due_days_text = self.query_one("#due_days", Input).value.strip() or "3"
        try:
            due_days = int(due_days_text)
        except ValueError as exc:
            raise ValidationError("Горизонт дней должен быть числом.") from exc
        config.due_soon_days = max(0, due_days)
        default_days_text = self.query_one("#default_deadline_days", Input).value.strip() or "14"
        try:
            default_days = int(default_days_text)
        except ValueError as exc:
            raise ValidationError("Срок по умолчанию должен быть числом дней.") from exc
        config.default_deadline_days = max(0, min(default_days, 3650))
        config.theme = select_str(self.query_one("#theme", Select).value, "textual-dark")
        config.notifications = self.query_one("#notifications", Checkbox).value
        config.save(getattr(self.app, "config_path", None))
        self.app.theme = config.theme  # type: ignore[attr-defined]
        self.dismiss(True)


class HelpScreen(ModalScreen[None]):
    BINDINGS = [Binding("escape", "close", "Закрыть", priority=True)]

    def compose(self) -> ComposeResult:
        with VerticalScroll(classes="modal-container"):
            yield Static("COMMTRACK · помощь", classes="modal-title")
            yield Static(
                "Основные действия\n"
                "  a — добавить в текущем разделе\n"
                "  r — обновить данные\n"
                "  ? — эта справка\n"
                "  q — выйти\n"
                "  Ctrl+S — настройки\n"
                "  Ctrl+E — экспорт\n\n"
                "Таблицы\n"
                "  Enter или кнопка «Открыть» — карточка заказа/клиента\n"
                "  В карточке доступны контакты, оплаты, смена статуса и дедлайна.\n\n"
                "Заказчики\n"
                "  В форме заказа и YCH-слота кнопка «+ Новый» создаёт заказчика\n"
                "  без выхода из формы и сразу выбирает его.\n"
                "  В строках таблиц TG/DS открывают контакт, если он есть.\n\n"
                "Контакты\n"
                "  Telegram открывается в браузере.\n"
                "  Discord с числовым ID открывается в браузере, иначе username копируется.\n\n"
                "Дедлайны\n"
                "  Просроченные подсвечены красным, сегодняшние — жёлтым.\n"
                "  Срок можно выбрать от даты создания или задать точной датой.\n"
                "  У свободного YCH-слота дедлайн появляется после бронирования.",
                classes="help-text",
            )
            with Horizontal(classes="form-actions"):
                yield Button("Закрыть", id="close", variant="primary")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "close":
            self.dismiss(None)

    def action_close(self) -> None:
        self.dismiss(None)
