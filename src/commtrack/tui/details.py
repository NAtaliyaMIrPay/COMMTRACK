from __future__ import annotations

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Static

from commtrack.formatting import payment_state_label
from commtrack.i18n import tr
from commtrack.models import Contact, Order, Payment
from commtrack.services import CommTrack, NotFoundError
from commtrack.tui.forms import (
    ClientFormScreen,
    CommissionFormScreen,
    ConfirmScreen,
    ContactFormScreen,
    DeadlineFormScreen,
    PaymentFormScreen,
    StatusFormScreen,
    YchSlotFormScreen,
)
from commtrack.tui.helpers import copy_text, deadline_display, money_text, open_contact
from commtrack.tui.widgets import ClickableDataTable, TableRowClicked
from commtrack.validation import deadline_days_label, format_money


class OrderDetailScreen(ModalScreen[None]):
    BINDINGS = [Binding("escape", "close", tr("Close"), priority=True)]

    def __init__(self, service: CommTrack, order_id: int) -> None:
        super().__init__()
        self.service = service
        self.order_id = order_id
        self.order = service.get_order(order_id)
        self.payments = service.list_payments(order_id=order_id)
        self.client = service.get_client(self.order.client_id) if self.order.client_id else None
        self.contact_map: dict[str, Contact] = {}
        self.payment_ids: list[int] = []

    def compose(self) -> ComposeResult:
        order = self.order
        with VerticalScroll(classes="modal-container detail"):
            yield Static(f"#{order.id} {order.kind_label} · {order.title}", classes="modal-title")
            yield Static(self._info_text(), classes="detail-body")
            if self.client and self.client.contacts:
                yield Static(tr("Contacts"), classes="section-title")
                with Horizontal(classes="contact-row"):
                    for contact in self.client.contacts:
                        self.contact_map[f"contact-{contact.id}"] = contact
                        yield Button(
                            f"{contact.platform_label}: {contact.display}",
                            id=f"contact-{contact.id}",
                            classes="contact-button",
                        )
                        yield Button(
                            tr("Copy"),
                            id=f"copy-{contact.id}",
                            classes="contact-copy",
                        )
            if self.payments:
                yield Static(tr("Payments"), classes="section-title")
                yield ClickableDataTable(id="payments", cursor_type="row", zebra_stripes=True)
                with Horizontal(classes="form-actions"):
                    yield Button(tr("Edit payment"), id="payment-edit")
                    yield Button(tr("Delete payment"), id="payment-delete", variant="error")
            with Horizontal(classes="form-actions"):
                yield Button(tr("Edit"), id="edit", variant="primary")
                yield Button(tr("Payment"), id="pay", variant="success")
                yield Button(tr("Status"), id="status")
                yield Button(tr("Deadline"), id="deadline", disabled=order.status == "open")
            with Horizontal(classes="form-actions"):
                yield Button(
                    tr("Restore from archive") if order.archived else tr("Archive"), id="archive"
                )
                yield Button(tr("Delete order"), id="delete", variant="error")
                yield Button(tr("Close"), id="close")

    def on_mount(self) -> None:
        self._populate_payments()

    def _populate_payments(self) -> None:
        if not self.payments:
            return
        table = self.query_one("#payments", DataTable)
        if not table.columns:
            table.add_column("ID", width=5)
            table.add_column(tr("Date"), width=12)
            table.add_column(tr("Amount"), width=16)
            table.add_column(tr("Method"), width=14)
            table.add_column(tr("Note"))
        self.payment_ids = []
        for payment in self.payments:
            self.payment_ids.append(payment.id)
            table.add_row(
                str(payment.id),
                payment.paid_at,
                money_text(payment.amount_minor, payment.currency),
                payment.method_label,
                payment.note or "—",
                key=str(payment.id),
            )

    def _info_text(self) -> Text:
        order = self.order
        text = Text()
        text.append(tr("Status: {status}\n", status=order.status_label), style="bold")
        text.append(tr("Client: {name}\n", name=order.client_name or "—"))
        if order.kind == "ych":
            text.append(
                tr(
                    "Project: {project} · slot {number}\n",
                    project=order.project_title or "—",
                    number=order.slot_number,
                )
            )
        if order.kind == "ych" and order.status == "open":
            text.append(tr("Deadline: appears after booking\n"))
        elif order.deadline_date:
            text.append(tr("Deadline: {value}", value=deadline_display(order)))
            if order.deadline_days is not None:
                text.append(
                    tr(" · {days} from creation", days=deadline_days_label(order.deadline_days)),
                    style="dim",
                )
            text.append("\n")
        else:
            text.append(tr("Deadline: —\n"))
        text.append(tr("Price: {value}\n", value=format_money(order.price_minor, order.currency)))
        text.append(tr("Paid: {value}\n", value=format_money(order.paid_minor, order.currency)))
        text.append(
            tr("Remaining: {value}\n", value=format_money(order.balance_minor, order.currency))
        )
        text.append(tr("Payment: {value}\n", value=payment_state_label(order.payment_state)))
        if order.description:
            text.append(tr("Description: {value}\n", value=order.description))
        if order.params:
            text.append(tr("Parameters:\n"), style="bold")
            for key, value in order.params.items():
                text.append(f"  {key} = {value}\n")
        if order.notes:
            text.append(tr("Notes: {value}\n", value=order.notes))
        return text

    def _reload(self) -> None:
        try:
            self.order = self.service.get_order(self.order_id)
        except NotFoundError:
            self.app.refresh_all()  # type: ignore[attr-defined]
            self.dismiss(None)
            return
        self.payments = self.service.list_payments(order_id=self.order_id)
        self.client = (
            self.service.get_client(self.order.client_id) if self.order.client_id else None
        )
        self.refresh(recompose=True)
        self.call_after_refresh(self._populate_payments)
        self.app.refresh_all()  # type: ignore[attr-defined]

    def _after_form(self, result: bool | None) -> None:
        if result:
            self._reload()

    def _confirm(self, message: str, callback, label: str | None = None) -> None:
        self.app.push_screen(ConfirmScreen(message, label or tr("Yes")), callback)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id.startswith("contact-"):
            contact = self.contact_map.get(button_id)
            if contact:
                if open_contact(self.app, contact):
                    self.notify(tr("Contact opened: {platform}.", platform=contact.platform_label))
                else:
                    self.notify(tr("Could not open the contact."), severity="error")
        elif button_id.startswith("copy-"):
            contact = self.contact_map.get(button_id)
            if contact:
                if copy_text(self.app, contact.handle):
                    self.notify(tr("Username copied."))
                else:
                    self.notify(tr("Clipboard is unavailable."), severity="warning")
        elif button_id == "edit":
            screen = (
                YchSlotFormScreen(self.order.ych_project_id or 0, order=self.order)
                if self.order.kind == "ych"
                else CommissionFormScreen(order=self.order)
            )
            self.app.push_screen(screen, self._after_form)
        elif button_id == "pay":
            self.app.push_screen(PaymentFormScreen(self.order), self._after_form)
        elif button_id == "status":
            self.app.push_screen(StatusFormScreen(self.order), self._after_form)
        elif button_id == "deadline":
            self.app.push_screen(DeadlineFormScreen(self.order), self._after_form)
        elif button_id == "archive":
            if self.order.archived:
                self.service.restore_order(self.order.id)
                self._reload()
            else:
                self._confirm(
                    tr("Archive order #{id}?", id=self.order.id),
                    self._do_archive,
                    "Archive",
                )
        elif button_id == "delete":
            self._confirm(
                tr("Delete order #{id} and all its payments?", id=self.order.id),
                self._do_delete,
                "Delete",
            )
        elif button_id == "payment-edit":
            payment = self._selected_payment()
            if payment:
                self.app.push_screen(
                    PaymentFormScreen(self.order, payment=payment), self._after_form
                )
        elif button_id == "payment-delete":
            payment = self._selected_payment()
            if payment:
                self._confirm(
                    tr(
                        "Delete payment {amount}?",
                        amount=format_money(payment.amount_minor, payment.currency),
                    ),
                    lambda result: self._delete_payment(payment, result),
                    "Delete",
                )
        elif button_id == "close":
            self.dismiss(None)

    def _selected_payment(self) -> Payment | None:
        if not self.payments:
            return None
        table = self.query_one("#payments", DataTable)
        index = table.cursor_row
        if 0 <= index < len(self.payments):
            return self.payments[index]
        self.notify(tr("Select a payment in the table."), severity="warning")
        return None

    def _do_archive(self, result: bool | None) -> None:
        if not result:
            return
        self.service.archive_order(self.order.id)
        self.dismiss(None)
        self.app.refresh_all()  # type: ignore[attr-defined]

    def _do_delete(self, result: bool | None) -> None:
        if not result:
            return
        self.service.delete_order(self.order.id)
        self.dismiss(None)
        self.app.refresh_all()  # type: ignore[attr-defined]

    def _delete_payment(self, payment: Payment, result: bool | None) -> None:
        if result:
            self.service.delete_payment(payment.id)
            self._reload()

    def action_close(self) -> None:
        self.dismiss(None)

    def on_key(self, event: events.Key) -> None:
        if event.key == "escape":
            self.dismiss(None)
            event.stop()


class ClientDetailScreen(ModalScreen[None]):
    BINDINGS = [Binding("escape", "close", tr("Close"), priority=True)]

    def __init__(self, service: CommTrack, client_id: int) -> None:
        super().__init__()
        self.service = service
        self.client_id = client_id
        self.client = service.get_client(client_id)
        self.contacts = self.client.contacts
        self.orders = service.list_orders(client_id=client_id)
        self.contact_ids: list[int] = []

    def compose(self) -> ComposeResult:
        client = self.client
        with VerticalScroll(classes="modal-container detail"):
            yield Static(
                tr("Client #{id} · {name}", id=client.id, name=client.name), classes="modal-title"
            )
            yield Static(client.notes or tr("No notes"), classes="detail-body")
            yield Static(tr("Contacts"), classes="section-title")
            yield ClickableDataTable(id="contacts", cursor_type="row", zebra_stripes=True)
            with Horizontal(classes="form-actions"):
                yield Button(tr("Open contact"), id="contact-open", variant="primary")
                yield Button(tr("Copy"), id="contact-copy")
                yield Button(tr("Edit contact"), id="contact-edit")
                yield Button(tr("Delete contact"), id="contact-delete", variant="error")
            yield Static(tr("Orders"), classes="section-title")
            yield ClickableDataTable(id="client-orders", cursor_type="row", zebra_stripes=True)
            with Horizontal(classes="form-actions"):
                yield Button(tr("Open order"), id="order-open", variant="primary")
                yield Button(tr("Add contact"), id="contact-add", variant="success")
                yield Button(tr("Edit client"), id="edit")
            with Horizontal(classes="form-actions"):
                yield Button(
                    tr("Restore from archive") if client.archived else tr("Archive"), id="archive"
                )
                yield Button(tr("Close"), id="close")

    def on_mount(self) -> None:
        self._populate_tables()

    def _populate_tables(self) -> None:
        contact_table = self.query_one("#contacts", DataTable)
        if not contact_table.columns:
            contact_table.add_column("ID", width=5)
            contact_table.add_column(tr("Platform"), width=12)
            contact_table.add_column(tr("Contact"), width=24)
            contact_table.add_column(tr("Primary"), width=10)
            contact_table.add_column(tr("Note"))
        self.contact_ids = []
        for contact in self.contacts:
            self.contact_ids.append(contact.id)
            contact_table.add_row(
                str(contact.id),
                contact.platform_label,
                contact.display,
                tr("yes") if contact.is_primary else "",
                contact.note or "—",
                key=str(contact.id),
            )
        order_table = self.query_one("#client-orders", DataTable)
        if not order_table.columns:
            order_table.add_column("ID", width=5)
            order_table.add_column(tr("Type"), width=10)
            order_table.add_column(tr("Title"))
            order_table.add_column(tr("Deadline"), width=18)
            order_table.add_column(tr("Status"), width=16)
            order_table.add_column(tr("Remaining"), width=16)
        for order in self.orders:
            order_table.add_row(
                str(order.id),
                order.kind_label,
                order.title,
                deadline_display(order),
                order.status_label,
                money_text(order.balance_minor, order.currency),
                key=str(order.id),
            )

    def _selected_contact(self) -> Contact | None:
        if not self.contacts:
            self.notify(tr("The client has no contacts."), severity="warning")
            return None
        table = self.query_one("#contacts", DataTable)
        index = table.cursor_row
        if 0 <= index < len(self.contacts):
            return self.contacts[index]
        self.notify(tr("Select a contact in the table."), severity="warning")
        return None

    def _selected_order(self) -> Order | None:
        if not self.orders:
            self.notify(tr("The client has no orders."), severity="warning")
            return None
        table = self.query_one("#client-orders", DataTable)
        index = table.cursor_row
        if 0 <= index < len(self.orders):
            return self.orders[index]
        self.notify(tr("Select an order in the table."), severity="warning")
        return None

    def _reload(self) -> None:
        try:
            self.client = self.service.get_client(self.client_id)
        except NotFoundError:
            self.dismiss(None)
            self.app.refresh_all()  # type: ignore[attr-defined]
            return
        self.contacts = self.client.contacts
        self.orders = self.service.list_orders(client_id=self.client_id)
        self.refresh(recompose=True)
        self.call_after_refresh(self._populate_tables)
        self.app.refresh_all()  # type: ignore[attr-defined]

    def _after_form(self, result: bool | None) -> None:
        if result:
            self._reload()

    def _open_client_order(self, order_id: int) -> None:
        if any(
            isinstance(screen, OrderDetailScreen) and screen.order_id == order_id
            for screen in self.app.screen_stack
        ):
            return
        self.app.push_screen(
            OrderDetailScreen(self.service, order_id),
            self._after_order,
        )

    def on_data_table_row_selected(self, event: ClickableDataTable.RowSelected) -> None:
        if event.data_table.id == "contacts":
            try:
                contact_id = int(event.row_key.value)
            except (TypeError, ValueError):
                return
            contact = next((item for item in self.contacts if item.id == contact_id), None)
            if contact and not open_contact(self.app, contact):
                self.notify(tr("Could not open the contact."), severity="error")
        elif event.data_table.id == "client-orders":
            try:
                order_id = int(event.row_key.value)
            except (TypeError, ValueError):
                return
            self._open_client_order(order_id)

    def on_table_row_clicked(self, event: TableRowClicked) -> None:
        if event.data_table.id == "contacts":
            index = event.row_index
            if 0 <= index < len(self.contacts):
                if not open_contact(self.app, self.contacts[index]):
                    self.notify(tr("Could not open the contact."), severity="error")
        elif event.data_table.id == "client-orders":
            index = event.row_index
            if 0 <= index < len(self.orders):
                self._open_client_order(self.orders[index].id)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id == "contact-open":
            contact = self._selected_contact()
            if contact:
                if not open_contact(self.app, contact):
                    self.notify(tr("Could not open the contact."), severity="error")
        elif button_id == "contact-copy":
            contact = self._selected_contact()
            if contact and not copy_text(self.app, contact.handle):
                self.notify(tr("Clipboard is unavailable."), severity="warning")
        elif button_id == "contact-edit":
            contact = self._selected_contact()
            if contact:
                self.app.push_screen(
                    ContactFormScreen(self.client_id, contact=contact), self._after_form
                )
        elif button_id == "contact-delete":
            contact = self._selected_contact()
            if contact:
                self.app.push_screen(
                    ConfirmScreen(
                        tr("Delete contact {platform}?", platform=contact.platform_label),
                        tr("Delete"),
                    ),
                    lambda result: self._delete_contact(contact, result),
                )
        elif button_id == "contact-add":
            self.app.push_screen(ContactFormScreen(self.client_id), self._after_form)
        elif button_id == "order-open":
            order = self._selected_order()
            if order:
                self._open_client_order(order.id)
        elif button_id == "edit":
            self.app.push_screen(
                ClientFormScreen(self.client_id, self.client.name, self.client.notes),
                self._after_form,
            )
        elif button_id == "archive":
            if self.client.archived:
                self.service.update_client(self.client_id, archived=False)
                self._reload()
            else:
                self.app.push_screen(
                    ConfirmScreen(
                        tr("Archive client {name}?", name=self.client.name), tr("Archive")
                    ),
                    self._archive,
                )
        elif button_id == "close":
            self.dismiss(None)

    def _after_order(self, result: None) -> None:
        self._reload()

    def _delete_contact(self, contact: Contact, result: bool | None) -> None:
        if result:
            self.service.remove_contact(contact.id)
            self._reload()

    def _archive(self, result: bool | None) -> None:
        if result:
            self.service.update_client(self.client_id, archived=True)
            self.dismiss(None)
            self.app.refresh_all()  # type: ignore[attr-defined]

    def action_close(self) -> None:
        self.dismiss(None)

    def on_key(self, event: events.Key) -> None:
        if event.key == "escape":
            self.dismiss(None)
            event.stop()
