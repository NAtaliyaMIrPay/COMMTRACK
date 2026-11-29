from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widget import Widget
from textual.widgets import Button, Checkbox, DataTable, Input, Select, Static

from commtrack.formatting import (
    contact_pill,
    rich_deadline,
    rich_money,
    rich_status,
)
from commtrack.i18n import plural_days, tr
from commtrack.models import EarningsRow, Order, YchProject
from commtrack.services import CommTrack
from commtrack.tui.details import ClientDetailScreen, OrderDetailScreen
from commtrack.tui.forms import (
    ClientFormScreen,
    CommissionFormScreen,
    ConfirmScreen,
    ContactFormScreen,
    ExportFormScreen,
    SettingsFormScreen,
    YchProjectFormScreen,
    YchSlotFormScreen,
)
from commtrack.tui.helpers import (
    activate_contact,
    open_contact,
    status_options,
)
from commtrack.tui.widgets import ClickableDataTable, TableRowClicked
from commtrack.validation import current_month, format_money, parse_month


class Pane(Widget):
    @property
    def service(self) -> CommTrack:
        return self.app.service  # type: ignore[attr-defined]

    def notify_error(self, message: str) -> None:
        self.notify(message, severity="error")

    def after_change(self, result: bool | None) -> None:
        if result:
            self.app.refresh_all()  # type: ignore[attr-defined]

    def _selected_index(self, table: DataTable, count: int) -> int | None:
        if count <= 0:
            return None
        index = table.cursor_row
        if 0 <= index < count:
            return index
        return None

    def open_order(self, order_id: int) -> None:
        for screen in self.app.screen_stack:
            if isinstance(screen, OrderDetailScreen) and screen.order_id == order_id:
                return
        self.app.push_screen(
            OrderDetailScreen(self.service, order_id), lambda _: self.refresh_data()
        )

    def open_client_contact(self, client_id: int | None, platform: str) -> None:
        if client_id is None:
            return
        try:
            client = self.service.get_client(client_id)
        except LookupError:
            return
        contact = client.contact_for(platform)
        if contact is None:
            return
        action = activate_contact(self.app, contact)
        if action == "copied":
            self.notify(tr("Discord username copied."))
        elif action == "failed":
            self.notify(tr("Could not open the contact."), severity="error")


class DashboardPane(Pane):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.orders: list[Order] = []

    def compose(self) -> ComposeResult:
        yield Static(id="dash-summary", classes="summary")
        yield Static(id="dash-money", classes="money-line")
        yield Static(tr("Active orders and deadlines"), classes="section-title")
        yield ClickableDataTable(id="dash-table", cursor_type="row", zebra_stripes=True)
        with Horizontal(classes="toolbar"):
            yield Button(tr("+ Commission"), id="dash-add-commission", variant="primary")
            yield Button("+ YCH", id="dash-add-ych", variant="success")
            yield Button(tr("Refresh"), id="dash-refresh")
            yield Button(tr("Export"), id="dash-export")
            yield Button(tr("Settings"), id="dash-settings")

    def on_mount(self) -> None:
        table = self.query_one("#dash-table", DataTable)
        table.add_column("ID", width=4)
        table.add_column(tr("Type"), width=7)
        table.add_column(tr("Title"))
        table.add_column(tr("Client"), width=12)
        table.add_column(tr("Deadline"), width=18)
        table.add_column(tr("Status"), width=14)
        table.add_column(tr("Remaining"), width=10)
        self.refresh_data()

    def refresh_data(self) -> None:
        service = self.service
        dashboard = service.dashboard()
        self.orders = [order for order in service.list_orders() if order.is_active]
        orders = self.orders
        summary = Text()
        summary.append(tr("Active orders: {count}", count=dashboard.active_count), style="bold")
        summary.append(tr("   Open YCH slots: {count}", count=dashboard.open_slots), style="cyan")
        if dashboard.overdue:
            summary.append(
                tr("   Overdue: {count}", count=len(dashboard.overdue)), style="bold red"
            )
        if dashboard.today:
            summary.append(tr("   Today: {count}", count=len(dashboard.today)), style="bold yellow")
        if dashboard.soon:
            summary.append(
                tr(
                    "   Upcoming {days}: {count}",
                    days=plural_days(dashboard.due_soon_days),
                    count=len(dashboard.soon),
                ),
                style="yellow",
            )
        self.query_one("#dash-summary", Static).update(summary)
        money_lines: list[Text] = []
        for item in dashboard.totals:
            line = Text()
            line.append(item.currency, style="bold")
            line.append(tr("  expected "))
            line.append(format_money(item.expected_minor, item.currency))
            line.append(tr("  received "))
            line.append(format_money(item.received_minor, item.currency))
            line.append(tr("  remaining "))
            line.append(format_money(item.outstanding_minor, item.currency), style="bold")
            money_lines.append(line)
        if dashboard.month_received:
            line = Text()
            line.append(tr("Received in {month}: ", month=dashboard.month), style="dim")
            line.append(
                " · ".join(
                    format_money(item.received_minor, item.currency)
                    for item in dashboard.month_received
                )
            )
            money_lines.append(line)
        self.query_one("#dash-money", Static).update(
            Text("\n").join(money_lines) if money_lines else Text(tr("No money yet."), style="dim")
        )
        table = self.query_one("#dash-table", DataTable)
        table.clear()
        for order in orders:
            table.add_row(
                str(order.id),
                order.kind_label,
                order.title + (tr(" (archived)") if order.archived else ""),
                order.client_name or "—",
                rich_deadline(order, service.config.due_soon_days),
                rich_status(order),
                rich_money(order.balance_minor, order.currency),
                key=str(order.id),
            )

    def on_data_table_row_selected(self, event: ClickableDataTable.RowSelected) -> None:
        if event.data_table.id != "dash-table":
            return
        try:
            order_id = int(event.row_key.value)
        except (TypeError, ValueError):
            return
        self.open_order(order_id)

    def on_table_row_clicked(self, event: TableRowClicked) -> None:
        if event.data_table.id != "dash-table":
            return
        index = event.row_index
        if 0 <= index < len(self.orders):
            self.open_order(self.orders[index].id)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id == "dash-add-commission":
            self.app.push_screen(CommissionFormScreen(), self.after_change)
        elif button_id == "dash-add-ych":
            self.app.push_screen(YchProjectFormScreen(), self.after_change)
        elif button_id == "dash-refresh":
            self.app.refresh_all()  # type: ignore[attr-defined]
        elif button_id == "dash-export":
            self.app.push_screen(ExportFormScreen(), self.after_change)
        elif button_id == "dash-settings":
            self.app.push_screen(SettingsFormScreen(), self.after_change)

    def action_add(self) -> None:
        self.app.push_screen(CommissionFormScreen(), self.after_change)


class CommissionsPane(Pane):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.orders: list[Order] = []

    def compose(self) -> ComposeResult:
        with Horizontal(classes="toolbar"):
            yield Input(placeholder=tr("Search by title/client, Enter"), id="comm-search")
            yield Select(
                [(tr("All statuses"), "")] + status_options("commission"),
                id="comm-filter-status",
                value="",
                allow_blank=False,
            )
            yield Button(tr("Add"), id="comm-add", variant="primary")
            yield Button(tr("Open"), id="comm-open")
            yield Button(tr("Refresh"), id="comm-refresh")
        with Horizontal(classes="toolbar secondary"):
            yield Checkbox(tr("Show archived"), id="comm-archive", compact=True)
        yield ClickableDataTable(id="commission-table", cursor_type="row", zebra_stripes=True)

    def on_mount(self) -> None:
        table = self.query_one("#commission-table", DataTable)
        table.add_column("ID", width=4)
        table.add_column(tr("Title"))
        table.add_column(tr("Client"), width=8)
        table.add_column(tr("Deadline"), width=16)
        table.add_column(tr("Status"), width=12)
        self.comm_tg_column = len(table.ordered_columns)
        table.add_column("TG", width=4)
        self.comm_ds_column = len(table.ordered_columns)
        table.add_column("DS", width=4)
        table.add_column(tr("Paid"), width=8)
        table.add_column(tr("Remaining"), width=8)
        self.refresh_data()

    def refresh_data(self) -> None:
        search = self.query_one("#comm-search", Input).value.strip() or None
        status_select = self.query_one("#comm-filter-status", Select)
        status = str(status_select.value) if status_select.value else None
        show_archived = self.query_one("#comm-archive", Checkbox).value
        self.orders = self.service.list_orders(
            kind="commission",
            status=status or None,
            search=search,
            include_archived=show_archived,
        )
        orders = self.orders
        clients = {client.id: client for client in self.service.list_clients(include_archived=True)}
        table = self.query_one("#commission-table", DataTable)
        table.clear()
        for order in orders:
            client = clients.get(order.client_id) if order.client_id else None
            telegram = client.contact_for("telegram") if client else None
            discord = client.contact_for("discord") if client else None
            table.add_row(
                str(order.id),
                order.title,
                order.client_name or "—",
                rich_deadline(order, self.service.config.due_soon_days),
                rich_status(order),
                contact_pill(telegram, "telegram"),
                contact_pill(discord, "discord"),
                rich_money(order.paid_minor, order.currency),
                rich_money(order.balance_minor, order.currency),
                key=str(order.id),
            )

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "comm-search":
            self.refresh_data()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "comm-filter-status":
            self.refresh_data()

    def on_checkbox_changed(self, event: Checkbox.Changed) -> None:
        if event.checkbox.id == "comm-archive":
            self.refresh_data()

    def _selected_order(self) -> Order | None:
        table = self.query_one("#commission-table", DataTable)
        index = self._selected_index(table, len(self.orders))
        if index is None:
            return None
        return self.orders[index]

    def on_data_table_row_selected(self, event: ClickableDataTable.RowSelected) -> None:
        if event.data_table.id != "commission-table":
            return
        try:
            order_id = int(event.row_key.value)
        except (TypeError, ValueError):
            return
        self.open_order(order_id)

    def on_table_row_clicked(self, event: TableRowClicked) -> None:
        if event.data_table.id != "commission-table":
            return
        index = event.row_index
        if 0 <= index < len(self.orders):
            order = self.orders[index]
            if event.column_index == self.comm_tg_column:
                self.open_client_contact(order.client_id, "telegram")
            elif event.column_index == self.comm_ds_column:
                self.open_client_contact(order.client_id, "discord")
            else:
                self.open_order(order.id)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id == "comm-add":
            self.app.push_screen(CommissionFormScreen(), self.after_change)
        elif button_id == "comm-open":
            order = self._selected_order()
            if order:
                self.open_order(order.id)
            else:
                self.notify(tr("Select an order in the table."), severity="warning")
        elif button_id == "comm-refresh":
            self.app.refresh_all()  # type: ignore[attr-defined]

    def action_add(self) -> None:
        self.app.push_screen(CommissionFormScreen(), self.after_change)


class YchPane(Pane):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.selected_project_id: int | None = None
        self.projects: list[YchProject] = []
        self.slots: list[Order] = []

    def compose(self) -> ComposeResult:
        with Horizontal(classes="toolbar"):
            yield Button(tr("+ Project"), id="ych-add-project", variant="primary")
            yield Button(tr("+ Slot"), id="ych-add-slot", variant="success")
            yield Button(tr("Edit project"), id="ych-edit-project")
            yield Button(tr("Archive project"), id="ych-archive-project")
            yield Button(tr("Refresh"), id="ych-refresh")
        with Horizontal(classes="toolbar secondary"):
            yield Checkbox(tr("Show archived"), id="ych-archive", compact=True)
        yield Static(tr("YCH projects"), classes="section-title")
        yield ClickableDataTable(id="project-table", cursor_type="row", zebra_stripes=True)
        yield Static(id="ych-project-summary", classes="money-line")
        yield Static(tr("Selected project slots"), classes="section-title")
        yield ClickableDataTable(id="slot-table", cursor_type="row", zebra_stripes=True)

    def on_mount(self) -> None:
        project_table = self.query_one("#project-table", DataTable)
        project_table.add_column("ID", width=4)
        project_table.add_column(tr("Project"))
        project_table.add_column(tr("Status"), width=12)
        project_table.add_column(tr("Slots"), width=6)
        project_table.add_column(tr("Remaining"), width=10)
        slot_table = self.query_one("#slot-table", DataTable)
        slot_table.add_column("ID", width=4)
        slot_table.add_column("#", width=4)
        slot_table.add_column(tr("Client"), width=10)
        slot_table.add_column(tr("Deadline"), width=16)
        slot_table.add_column(tr("Status"), width=12)
        self.slot_tg_column = len(slot_table.ordered_columns)
        slot_table.add_column("TG", width=4)
        self.slot_ds_column = len(slot_table.ordered_columns)
        slot_table.add_column("DS", width=4)
        slot_table.add_column(tr("Remaining"), width=10)
        self.refresh_data()

    def refresh_data(self) -> None:
        show_archived = self.query_one("#ych-archive", Checkbox).value
        self.projects = self.service.list_ych_projects(include_archived=show_archived)
        project_table = self.query_one("#project-table", DataTable)
        project_table.clear()
        valid_ids = {project.id for project in self.projects}
        if self.selected_project_id not in valid_ids:
            self.selected_project_id = self.projects[0].id if self.projects else None
        for project in self.projects:
            project_table.add_row(
                str(project.id),
                project.title,
                project.status_label,
                f"{project.slots_created}/{project.slots_total}",
                format_money(project.outstanding_minor, project.currency),
                key=str(project.id),
            )
        self._refresh_slots()

    def _refresh_slots(self) -> None:
        selected = self._selected_project()
        archive_button = self.query_one("#ych-archive-project", Button)
        archive_button.label = (
            tr("Restore project")
            if selected is not None and selected.status == "archived"
            else tr("Archive project")
        )
        summary = self.query_one("#ych-project-summary", Static)
        if selected is None:
            summary.update(tr("No project selected."))
        else:
            summary.update(
                tr(
                    "{title} · expected {expected} · received {received} · remaining {remaining}",
                    title=selected.title,
                    expected=format_money(selected.expected_minor, selected.currency),
                    received=format_money(selected.paid_minor, selected.currency),
                    remaining=format_money(selected.outstanding_minor, selected.currency),
                )
            )
        slot_table = self.query_one("#slot-table", DataTable)
        slot_table.clear()
        self.slots = []
        if self.selected_project_id is None:
            return
        show_archived = self.query_one("#ych-archive", Checkbox).value
        self.slots = self.service.list_ych_slots(
            self.selected_project_id, include_archived=show_archived
        )
        clients = {client.id: client for client in self.service.list_clients(include_archived=True)}
        for order in self.slots:
            client = clients.get(order.client_id) if order.client_id else None
            telegram = client.contact_for("telegram") if client else None
            discord = client.contact_for("discord") if client else None
            slot_table.add_row(
                str(order.id),
                str(order.slot_number or "—"),
                order.client_name or "—",
                rich_deadline(order, self.service.config.due_soon_days),
                rich_status(order),
                contact_pill(telegram, "telegram"),
                contact_pill(discord, "discord"),
                rich_money(order.balance_minor, order.currency),
                key=str(order.id),
            )

    def on_checkbox_changed(self, event: Checkbox.Changed) -> None:
        if event.checkbox.id == "ych-archive":
            self.refresh_data()

    def _selected_project(self) -> YchProject | None:
        if self.selected_project_id is None:
            return None
        for project in self.projects:
            if project.id == self.selected_project_id:
                return project
        return None

    def on_data_table_row_selected(self, event: ClickableDataTable.RowSelected) -> None:
        if event.data_table.id == "project-table":
            try:
                self.selected_project_id = int(event.row_key.value)
            except (TypeError, ValueError):
                return
            self._refresh_slots()
        elif event.data_table.id == "slot-table":
            try:
                order_id = int(event.row_key.value)
            except (TypeError, ValueError):
                return
            self.open_order(order_id)

    def on_table_row_clicked(self, event: TableRowClicked) -> None:
        if event.data_table.id == "project-table":
            index = event.row_index
            if 0 <= index < len(self.projects):
                self.selected_project_id = self.projects[index].id
                self._refresh_slots()
        elif event.data_table.id == "slot-table":
            index = event.row_index
            if 0 <= index < len(self.slots):
                order = self.slots[index]
                if event.column_index == self.slot_tg_column:
                    self.open_client_contact(order.client_id, "telegram")
                elif event.column_index == self.slot_ds_column:
                    self.open_client_contact(order.client_id, "discord")
                else:
                    self.open_order(order.id)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id == "ych-add-project":
            self.app.push_screen(YchProjectFormScreen(), self.after_change)
        elif button_id == "ych-add-slot":
            if self.selected_project_id is None:
                self.notify(tr("Select a project first."), severity="warning")
                return
            self.app.push_screen(YchSlotFormScreen(self.selected_project_id), self.after_change)
        elif button_id == "ych-edit-project":
            project = self._selected_project()
            if project:
                self.app.push_screen(YchProjectFormScreen(project), self.after_change)
            else:
                self.notify(tr("Select a project."), severity="warning")
        elif button_id == "ych-archive-project":
            project = self._selected_project()
            if project is None:
                self.notify(tr("Select a project."), severity="warning")
            elif project.status == "archived":
                self.service.update_ych_project(project.id, status="open")
                self.refresh_data()
                self.app.refresh_all()  # type: ignore[attr-defined]
            else:
                self.app.push_screen(
                    ConfirmScreen(
                        tr("Archive project {title}?", title=project.title), tr("Archive")
                    ),
                    self._archive_project,
                )
        elif button_id == "ych-refresh":
            self.app.refresh_all()  # type: ignore[attr-defined]

    def _archive_project(self, result: bool | None) -> None:
        if result and self.selected_project_id is not None:
            self.service.archive_ych_project(self.selected_project_id)
            self.refresh_data()
            self.app.refresh_all()  # type: ignore[attr-defined]

    def action_add(self) -> None:
        self.app.push_screen(YchProjectFormScreen(), self.after_change)


class ClientsPane(Pane):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.selected_client_id: int | None = None
        self.clients = []
        self.contacts = []

    def compose(self) -> ComposeResult:
        with Horizontal(classes="toolbar"):
            yield Input(placeholder=tr("Search by name, Enter"), id="client-search")
            yield Button(tr("+ Client"), id="client-add", variant="primary")
            yield Button(tr("Open"), id="client-open")
            yield Button(tr("+ Contact"), id="client-contact-add", variant="success")
            yield Button(tr("Refresh"), id="client-refresh")
        with Horizontal(classes="toolbar secondary"):
            yield Checkbox(tr("Show archived"), id="client-archive", compact=True)
        yield Static(tr("Clients"), classes="section-title")
        yield ClickableDataTable(id="client-table", cursor_type="row", zebra_stripes=True)
        yield Static(tr("Selected client contacts"), classes="section-title")
        yield ClickableDataTable(id="contact-table", cursor_type="row", zebra_stripes=True)

    def on_mount(self) -> None:
        client_table = self.query_one("#client-table", DataTable)
        client_table.add_column("ID", width=4)
        client_table.add_column(tr("Name"))
        self.client_tg_column = len(client_table.ordered_columns)
        client_table.add_column("TG", width=4)
        self.client_ds_column = len(client_table.ordered_columns)
        client_table.add_column("DS", width=4)
        client_table.add_column(tr("Contacts"))
        client_table.add_column(tr("Notes"))
        contact_table = self.query_one("#contact-table", DataTable)
        contact_table.add_column("ID", width=5)
        contact_table.add_column(tr("Platform"), width=12)
        contact_table.add_column(tr("Contact"), width=28)
        contact_table.add_column(tr("Primary"), width=10)
        contact_table.add_column(tr("Note"))
        self.refresh_data()

    def refresh_data(self) -> None:
        search = self.query_one("#client-search", Input).value.strip() or None
        show_archived = self.query_one("#client-archive", Checkbox).value
        self.clients = self.service.list_clients(search=search, include_archived=show_archived)
        client_table = self.query_one("#client-table", DataTable)
        client_table.clear()
        valid_ids = {client.id for client in self.clients}
        if self.selected_client_id not in valid_ids:
            self.selected_client_id = self.clients[0].id if self.clients else None
        for client in self.clients:
            contacts = ", ".join(contact.platform_label for contact in client.contacts) or "—"
            client_table.add_row(
                str(client.id),
                client.name + (tr(" (archived)") if client.archived else ""),
                contact_pill(client.contact_for("telegram"), "telegram"),
                contact_pill(client.contact_for("discord"), "discord"),
                contacts,
                client.notes or "—",
                key=str(client.id),
            )
        self._refresh_contacts()

    def _refresh_contacts(self) -> None:
        contact_table = self.query_one("#contact-table", DataTable)
        contact_table.clear()
        self.contacts = []
        if self.selected_client_id is None:
            return
        try:
            client = self.service.get_client(self.selected_client_id)
        except LookupError:
            self.selected_client_id = None
            return
        self.contacts = client.contacts
        for contact in self.contacts:
            contact_table.add_row(
                str(contact.id),
                contact.platform_label,
                contact.display,
                tr("yes") if contact.is_primary else "",
                contact.note or "—",
                key=str(contact.id),
            )

    def _selected_client(self):
        if self.selected_client_id is None:
            return None
        try:
            return self.service.get_client(self.selected_client_id)
        except LookupError:
            return None

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "client-search":
            self.refresh_data()

    def on_checkbox_changed(self, event: Checkbox.Changed) -> None:
        if event.checkbox.id == "client-archive":
            self.refresh_data()

    def on_data_table_row_selected(self, event: ClickableDataTable.RowSelected) -> None:
        if event.data_table.id == "client-table":
            try:
                self.selected_client_id = int(event.row_key.value)
            except (TypeError, ValueError):
                return
            self._refresh_contacts()
        elif event.data_table.id == "contact-table":
            try:
                contact_id = int(event.row_key.value)
            except (TypeError, ValueError):
                return
            contact = next((item for item in self.contacts if item.id == contact_id), None)
            if contact:
                if not open_contact(self.app, contact):
                    self.notify(tr("Could not open the contact."), severity="error")

    def on_table_row_clicked(self, event: TableRowClicked) -> None:
        if event.data_table.id == "client-table":
            index = event.row_index
            if 0 <= index < len(self.clients):
                client = self.clients[index]
                if event.column_index == self.client_tg_column:
                    self.open_client_contact(client.id, "telegram")
                elif event.column_index == self.client_ds_column:
                    self.open_client_contact(client.id, "discord")
                else:
                    self.selected_client_id = client.id
                    self._refresh_contacts()
        elif event.data_table.id == "contact-table":
            index = event.row_index
            if 0 <= index < len(self.contacts):
                if not open_contact(self.app, self.contacts[index]):
                    self.notify(tr("Could not open the contact."), severity="error")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id == "client-add":
            self.app.push_screen(ClientFormScreen(), self.after_change)
        elif button_id == "client-open":
            client = self._selected_client()
            if client:
                self.app.push_screen(
                    ClientDetailScreen(self.service, client.id),
                    lambda _: self.refresh_data(),
                )
            else:
                self.notify(tr("Select a client."), severity="warning")
        elif button_id == "client-contact-add":
            if self.selected_client_id is None:
                self.notify(tr("Select a client first."), severity="warning")
                return
            self.app.push_screen(ContactFormScreen(self.selected_client_id), self.after_change)
        elif button_id == "client-refresh":
            self.app.refresh_all()  # type: ignore[attr-defined]

    def action_add(self) -> None:
        self.app.push_screen(ClientFormScreen(), self.after_change)


class EarningsPane(Pane):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.report_rows: list[EarningsRow] = []

    def compose(self) -> ComposeResult:
        with Horizontal(classes="toolbar"):
            yield Input(current_month(), id="earn-month", placeholder="YYYY-MM")
            yield Select(
                [(tr("All types"), ""), (tr("Commissions"), "commission"), ("YCH", "ych")],
                id="earn-kind",
                value="",
                allow_blank=False,
            )
            yield Input(placeholder=tr("Currency"), id="earn-currency")
            yield Button(tr("Show"), id="earn-apply", variant="primary")
            yield Button(tr("Export"), id="earn-export")
            yield Button(tr("Backup"), id="earn-backup", variant="success")
        yield Static(tr("Earnings"), classes="section-title")
        yield ClickableDataTable(id="earnings-table", cursor_type="row", zebra_stripes=True)
        yield Static(tr("Payments for the period"), classes="section-title")
        yield ClickableDataTable(id="earnings-payments", cursor_type="row", zebra_stripes=True)

    def on_mount(self) -> None:
        earnings_table = self.query_one("#earnings-table", DataTable)
        earnings_table.add_column(tr("Currency"), width=8)
        earnings_table.add_column(tr("Type"), width=10)
        earnings_table.add_column(tr("Expected"), width=12)
        earnings_table.add_column(tr("Received"), width=12)
        earnings_table.add_column(tr("Remaining"), width=12)
        earnings_table.add_column(tr("Orders"), width=14)
        payments_table = self.query_one("#earnings-payments", DataTable)
        payments_table.add_column("ID", width=5)
        payments_table.add_column(tr("Order"), width=8)
        payments_table.add_column(tr("Date"), width=12)
        payments_table.add_column(tr("Amount"), width=16)
        payments_table.add_column(tr("Method"), width=16)
        payments_table.add_column(tr("Note"))
        self.refresh_data()

    def refresh_data(self) -> None:
        month_value = self.query_one("#earn-month", Input).value.strip() or None
        if month_value:
            try:
                parse_month(month_value)
            except Exception as exc:
                self.notify(str(exc), severity="error")
                return
        kind_value = self.query_one("#earn-kind", Select).value
        kind = str(kind_value) if kind_value else None
        currency = self.query_one("#earn-currency", Input).value.strip() or None
        try:
            report = self.service.earnings_report(month=month_value, kind=kind, currency=currency)
        except Exception as exc:
            self.notify(str(exc), severity="error")
            return
        self.report_rows = report.rows
        table = self.query_one("#earnings-table", DataTable)
        table.clear()
        for row in report.rows:
            table.add_row(
                row.currency,
                "YCH" if row.kind == "ych" else tr("Commission"),
                format_money(row.expected_minor, row.currency),
                format_money(row.received_minor, row.currency),
                format_money(row.outstanding_minor, row.currency),
                tr("{orders} ({paid} paid)", orders=row.orders_count, paid=row.paid_orders),
            )
        payments_table = self.query_one("#earnings-payments", DataTable)
        payments_table.clear()
        for payment in report.payments:
            payments_table.add_row(
                str(payment.id),
                str(payment.order_id),
                payment.paid_at,
                format_money(payment.amount_minor, payment.currency),
                payment.method_label,
                payment.note or "—",
                key=str(payment.id),
            )

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id in {"earn-month", "earn-currency"}:
            self.refresh_data()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "earn-kind":
            self.refresh_data()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id == "earn-apply":
            self.refresh_data()
        elif button_id == "earn-export":
            self.app.push_screen(ExportFormScreen(), self.after_change)
        elif button_id == "earn-backup":
            try:
                path = self.service.backup()
                self.notify(tr("Backup: {path}", path=path))
            except Exception as exc:
                self.notify(str(exc), severity="error")

    def action_add(self) -> None:
        self.app.push_screen(ExportFormScreen(), self.after_change)
