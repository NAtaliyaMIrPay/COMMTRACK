from __future__ import annotations

import functools
import json
import sqlite3
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import typer
from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from commtrack import __version__
from commtrack.config import Config, default_config_path
from commtrack.db import Database
from commtrack.formatting import (
    contact_text,
    payment_state_label,
    rich_contact,
    rich_deadline,
    rich_money,
    rich_status,
)
from commtrack.i18n import resolve_locale, set_locale
from commtrack.models import (
    Client,
    Dashboard,
    EarningsReport,
    Order,
    YchProject,
    client_to_dict,
    kind_label,
    order_to_dict,
    project_to_dict,
)
from commtrack.notifications import notify_due
from commtrack.services import CommTrack, NotFoundError
from commtrack.validation import (
    ValidationError,
    deadline_days_label,
    format_deadline,
    format_money,
    normalize_currency,
    parse_deadline,
    parse_money,
    parse_month,
    parse_params,
)

console = Console()
app = typer.Typer(
    name="commtrack",
    help="COMMTRACK — local tracker for commissions, YCH, deadlines, and earnings.",
    no_args_is_help=False,
    invoke_without_command=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)
add_app = typer.Typer(help="Add an order.")
client_app = typer.Typer(help="Clients and contacts.")
ych_app = typer.Typer(help="YCH projects and slots.")
app.add_typer(add_app, name="add")
app.add_typer(client_app, name="client")
app.add_typer(ych_app, name="ych")


@dataclass
class AppContext:
    db: Database
    config: Config
    config_path: Path


def handle_errors(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except (ValidationError, NotFoundError, ValueError, OSError, RuntimeError) as exc:
            console.print(f"[red]Error:[/red] {escape(str(exc))}")
            raise typer.Exit(1) from exc
        except sqlite3.Error as exc:
            console.print(f"[red]Database error:[/red] {escape(str(exc))}")
            raise typer.Exit(1) from exc

    return wrapper


def _service(ctx: typer.Context) -> CommTrack:
    app_ctx: AppContext = ctx.obj
    return CommTrack(app_ctx.db, app_ctx.config)


def _client_id(service: CommTrack, value: str | None) -> int | None:
    if value is None or not str(value).strip():
        return None
    return service.resolve_client(value).id


def _currency(service: CommTrack, value: str | None) -> str:
    return normalize_currency(value or service.config.default_currency)


def _money_input(value: str, currency: str) -> int:
    return parse_money(value, currency)


def _print_json(value: Any) -> None:
    typer.echo(json.dumps(value, ensure_ascii=False, indent=2, default=str))


def _payment_dict(payment) -> dict[str, Any]:
    return {
        "id": payment.id,
        "order_id": payment.order_id,
        "amount_minor": payment.amount_minor,
        "currency": payment.currency,
        "paid_at": payment.paid_at,
        "method": payment.method,
        "note": payment.note,
    }


def _dashboard_dict(dashboard: Dashboard) -> dict[str, Any]:
    def orders(items: list[Order]) -> list[dict[str, Any]]:
        return [order_to_dict(order) for order in items]

    return {
        "active_count": dashboard.active_count,
        "open_slots": dashboard.open_slots,
        "month": dashboard.month,
        "due_soon_days": dashboard.due_soon_days,
        "overdue": orders(dashboard.overdue),
        "today": orders(dashboard.today),
        "soon": orders(dashboard.soon),
        "no_deadline": orders(dashboard.no_deadline),
        "totals": [
            {
                "currency": item.currency,
                "expected_minor": item.expected_minor,
                "received_minor": item.received_minor,
                "outstanding_minor": item.outstanding_minor,
                "overpaid_minor": item.overpaid_minor,
            }
            for item in dashboard.totals
        ],
        "month_received": [
            {"currency": item.currency, "received_minor": item.received_minor}
            for item in dashboard.month_received
        ],
    }


def _order_table(orders: list[Order], config: Config) -> Table:
    wide = console.width >= 120
    table = Table(box=box.SIMPLE_HEAVY, header_style="bold cyan", expand=wide)
    table.add_column("ID", justify="right", no_wrap=True)
    table.add_column("Type", no_wrap=True)
    table.add_column("Title", overflow="fold")
    table.add_column("Client", overflow="fold", no_wrap=not wide)
    table.add_column("Deadline", no_wrap=True)
    table.add_column("Status", no_wrap=True)
    if wide:
        table.add_column("Price", justify="right", no_wrap=True)
        table.add_column("Paid", justify="right", no_wrap=True)
    table.add_column("Remaining", justify="right", no_wrap=True)
    for order in orders:
        cells = [
            str(order.id),
            order.kind_label,
            escape(order.title) + (" [dim](archived)[/dim]" if order.archived else ""),
            escape(order.client_name or "—"),
            rich_deadline(order, config.due_soon_days),
            rich_status(order),
        ]
        if wide:
            cells.extend(
                [
                    rich_money(order.price_minor, order.currency),
                    rich_money(order.paid_minor, order.currency),
                ]
            )
        cells.append(rich_money(order.balance_minor, order.currency))
        table.add_row(*cells)
    return table


def _project_table(projects: list[YchProject]) -> Table:
    wide = console.width >= 120
    table = Table(box=box.SIMPLE_HEAVY, header_style="bold cyan", expand=wide)
    table.add_column("ID", justify="right", no_wrap=True)
    table.add_column("Project", overflow="fold")
    table.add_column("Status", no_wrap=True)
    table.add_column("Slots", no_wrap=True)
    if wide:
        table.add_column("Expected", justify="right", no_wrap=True)
        table.add_column("Received", justify="right", no_wrap=True)
    table.add_column("Remaining", justify="right", no_wrap=True)
    for project in projects:
        cells = [
            str(project.id),
            escape(project.title),
            project.status_label,
            f"{project.slots_created}/{project.slots_total}",
        ]
        if wide:
            cells.extend(
                [
                    format_money(project.expected_minor, project.currency),
                    format_money(project.paid_minor, project.currency),
                ]
            )
        cells.append(format_money(project.outstanding_minor, project.currency))
        table.add_row(*cells)
    return table


def _client_table(clients: list[Client]) -> Table:
    table = Table(box=box.SIMPLE_HEAVY, header_style="bold cyan", expand=True)
    table.add_column("ID", justify="right", no_wrap=True)
    table.add_column("Name", overflow="fold")
    table.add_column("Contacts", overflow="fold")
    table.add_column("Note", overflow="fold")
    for client in clients:
        contacts = ", ".join(contact_text(contact) for contact in client.contacts) or "—"
        table.add_row(
            str(client.id),
            escape(client.name) + (" [dim](archived)[/dim]" if client.archived else ""),
            escape(contacts),
            escape(client.notes or "—"),
        )
    return table


def _payments_table(payments, config: Config) -> Table:
    table = Table(box=box.SIMPLE_HEAVY, header_style="bold cyan", expand=True)
    table.add_column("ID", justify="right", no_wrap=True)
    table.add_column("Date", no_wrap=True)
    table.add_column("Amount", justify="right", no_wrap=True)
    table.add_column("Method", no_wrap=True)
    table.add_column("Note", overflow="fold")
    for payment in payments:
        table.add_row(
            str(payment.id),
            payment.paid_at,
            format_money(payment.amount_minor, payment.currency),
            payment.method_label,
            escape(payment.note or "—"),
        )
    return table


def _show_contacts(client: Client) -> None:
    if not client.contacts:
        console.print("[dim]No contacts.[/dim]")
        return
    for contact in client.contacts:
        marker = " [cyan]*[/cyan]" if contact.is_primary else ""
        console.print(rich_contact(contact), marker, sep="")


def _show_order(service: CommTrack, order: Order, as_json: bool = False) -> None:
    payments = service.list_payments(order_id=order.id)
    client = service.get_client(order.client_id) if order.client_id else None
    project = service.get_ych_project(order.ych_project_id) if order.ych_project_id else None
    if as_json:
        _print_json(
            {
                "order": order_to_dict(order, payments),
                "client": client_to_dict(client) if client else None,
                "project": project_to_dict(project) if project else None,
            }
        )
        return
    title = f"#{order.id} {order.kind_label} · {order.title}"
    console.print(Panel.fit(f"[bold]{escape(title)}[/bold]", border_style="cyan"))
    info = Table.grid(padding=(0, 1))
    info.add_column(style="dim", no_wrap=True)
    info.add_column()
    info.add_row("Type", order.kind_label)
    info.add_row("Status", order.status_label)
    info.add_row("Client", escape(order.client_name or "—"))
    if project:
        info.add_row(
            "YCH project",
            f"#{project.id} {escape(project.title)} · slot {order.slot_number}",
        )
    if order.deadline_date:
        info.add_row(
            "Deadline",
            format_deadline(order.deadline_date, order.deadline_time),
        )
    elif order.kind == "ych" and order.status == "open":
        info.add_row("Deadline", "[dim]appears after booking[/dim]")
    else:
        info.add_row("Deadline", "—")
    if order.deadline_days is not None:
        info.add_row("Term", f"{deadline_days_label(order.deadline_days)} from creation")
    info.add_row("Price", format_money(order.price_minor, order.currency))
    info.add_row("Paid", format_money(order.paid_minor, order.currency))
    info.add_row("Remaining", format_money(order.balance_minor, order.currency))
    info.add_row("Payment", payment_state_label(order.payment_state))
    if order.description:
        info.add_row("Description", escape(order.description))
    if order.params:
        info.add_row(
            "Parameters",
            "\n".join(f"{escape(key)} = {escape(value)}" for key, value in order.params.items()),
        )
    if order.notes:
        info.add_row("Notes", escape(order.notes))
    console.print(info)
    if client:
        console.print("\n[bold]Client contacts[/bold]")
        _show_contacts(client)
    if payments:
        console.print("\n[bold]Payments[/bold]")
        console.print(_payments_table(payments, service.config))
    else:
        console.print("\n[dim]No payments yet.[/dim]")


def _show_client(client: Client, as_json: bool = False) -> None:
    if as_json:
        _print_json(client_to_dict(client))
        return
    console.print(
        Panel.fit(
            f"[bold]Client #{client.id} · {escape(client.name)}[/bold]",
            border_style="cyan",
        )
    )
    if client.notes:
        console.print(escape(client.notes))
    console.print("\n[bold]Contacts[/bold]")
    _show_contacts(client)


def _show_project(service: CommTrack, project: YchProject, as_json: bool = False) -> None:
    slots = service.list_ych_slots(project.id, include_archived=True)
    if as_json:
        _print_json(
            {
                "project": project_to_dict(project),
                "slots": [
                    order_to_dict(slot, service.list_payments(order_id=slot.id)) for slot in slots
                ],
            }
        )
        return
    console.print(
        Panel.fit(
            f"[bold]YCH project #{project.id} · {escape(project.title)}[/bold]",
            border_style="magenta",
        )
    )
    info = Table.grid(padding=(0, 1))
    info.add_column(style="dim", no_wrap=True)
    info.add_column()
    info.add_row("Status", project.status_label)
    info.add_row("Base price", format_money(project.base_price_minor, project.currency))
    info.add_row("Slots", f"{project.slots_created} created / {project.slots_total} requested")
    info.add_row("Open", str(project.slots_open))
    info.add_row("Expected", format_money(project.expected_minor, project.currency))
    info.add_row("Received", format_money(project.paid_minor, project.currency))
    info.add_row("Remaining", format_money(project.outstanding_minor, project.currency))
    if project.description:
        info.add_row("Description", escape(project.description))
    console.print(info)
    if slots:
        console.print("\n[bold]Slots[/bold]")
        console.print(_order_table(slots, service.config))
    else:
        console.print("\n[dim]No slots yet.[/dim]")


def _show_dashboard(service: CommTrack, as_json: bool = False) -> None:
    dashboard = service.dashboard()
    if as_json:
        _print_json(_dashboard_dict(dashboard))
        return
    summary = Text()
    summary.append(f"Active orders: {dashboard.active_count}", style="bold")
    summary.append(f" · open YCH slots: {dashboard.open_slots}", style="cyan")
    if dashboard.overdue:
        summary.append(f" · overdue: {len(dashboard.overdue)}", style="bold red")
    if dashboard.today:
        summary.append(f" · today: {len(dashboard.today)}", style="bold yellow")
    console.print(Panel(summary, title="COMMTRACK", border_style="cyan"))
    if dashboard.totals:
        money_table = Table(box=box.SIMPLE, header_style="bold")
        money_table.add_column("Currency")
        money_table.add_column("Expected", justify="right")
        money_table.add_column("Received", justify="right")
        money_table.add_column("Remaining", justify="right")
        for item in dashboard.totals:
            money_table.add_row(
                item.currency,
                format_money(item.expected_minor, item.currency),
                format_money(item.received_minor, item.currency),
                format_money(item.outstanding_minor, item.currency),
            )
        console.print(money_table)
    if dashboard.month_received:
        month_text = " · ".join(
            format_money(item.received_minor, item.currency) for item in dashboard.month_received
        )
        console.print(f"[dim]Received in {dashboard.month}:[/dim] {month_text}")
    for title, orders in (
        ("Overdue", dashboard.overdue),
        ("Today", dashboard.today),
        (f"Upcoming {dashboard.due_soon_days} days", dashboard.soon),
        ("No deadline", dashboard.no_deadline),
    ):
        if not orders:
            continue
        console.print(f"\n[bold]{title}[/bold]")
        console.print(_order_table(orders, service.config))
    if not any((dashboard.overdue, dashboard.today, dashboard.soon, dashboard.no_deadline)):
        console.print("[green]No active deadlines.[/green]")


def _show_stats(report: EarningsReport, as_json: bool = False) -> None:
    if as_json:
        _print_json(
            {
                "month": report.month,
                "rows": [
                    {
                        "currency": row.currency,
                        "kind": row.kind,
                        "expected_minor": row.expected_minor,
                        "received_minor": row.received_minor,
                        "outstanding_minor": row.outstanding_minor,
                        "overpaid_minor": row.overpaid_minor,
                        "orders_count": row.orders_count,
                        "paid_orders": row.paid_orders,
                    }
                    for row in report.rows
                ],
                "payments": [_payment_dict(payment) for payment in report.payments],
            }
        )
        return
    title = f"Earnings for {report.month}" if report.month else "Earnings for all time"
    console.print(Panel.fit(f"[bold]{title}[/bold]", border_style="green"))
    table = Table(box=box.SIMPLE_HEAVY, header_style="bold cyan", expand=True)
    table.add_column("Currency")
    table.add_column("Type")
    table.add_column("Expected", justify="right")
    table.add_column("Received", justify="right")
    table.add_column("Remaining", justify="right")
    table.add_column("Orders", justify="right")
    for row in report.rows:
        table.add_row(
            row.currency,
            kind_label(row.kind),
            format_money(row.expected_minor, row.currency),
            format_money(row.received_minor, row.currency),
            format_money(row.outstanding_minor, row.currency),
            f"{row.orders_count} ({row.paid_orders} paid)",
        )
    if report.rows:
        console.print(table)
    else:
        console.print("[dim]No data for this period.[/dim]")


@app.callback()
def main(
    ctx: typer.Context,
    db: Path | None = typer.Option(
        None, "--db", help="SQLite database path. Default: ~/.local/share/commtrack/commtrack.db."
    ),
    config: Path | None = typer.Option(
        None, "--config", help="config.toml path. Default: ~/.config/commtrack/config.toml."
    ),
) -> None:
    config_path = config or default_config_path()
    database = Database(db) if db else Database()
    configuration = Config.load(config_path)
    set_locale(resolve_locale(configuration.language))
    ctx.obj = AppContext(database, configuration, config_path)
    if ctx.invoked_subcommand is None:
        if sys.stdout.isatty():
            from commtrack.tui.app import run_tui

            run_tui(database, configuration, config_path)
            raise typer.Exit()
        typer.echo(ctx.get_help())
        raise typer.Exit()


@app.command()
@handle_errors
def init(
    ctx: typer.Context,
    currency: str | None = typer.Option(None, "--currency", help="Default currency, e.g. RUB."),
    due_days: int | None = typer.Option(
        None, "--due-days", help="Upcoming deadline horizon in days."
    ),
    default_deadline_days: int | None = typer.Option(
        None,
        "--default-deadline-days",
        help="Default term for new orders and booked slots.",
    ),
    theme: str | None = typer.Option(None, "--theme", help="Textual theme."),
    language: str | None = typer.Option(
        None, "--language", help="Interface language: auto, en, ru."
    ),
    notifications: bool = typer.Option(True, "--notifications/--no-notifications"),
) -> None:
    """Create the config and database."""
    app_ctx: AppContext = ctx.obj
    if currency:
        app_ctx.config.default_currency = normalize_currency(currency)
    if due_days is not None:
        app_ctx.config.due_soon_days = max(0, due_days)
    if default_deadline_days is not None:
        app_ctx.config.default_deadline_days = max(0, min(default_deadline_days, 3650))
    if theme:
        app_ctx.config.theme = theme
    if language is not None:
        normalized = language.strip().lower()
        if normalized not in {"auto", "en", "ru"}:
            raise ValidationError("Language must be auto, en, or ru.")
        app_ctx.config.language = normalized
    app_ctx.config.notifications = notifications
    config_path = app_ctx.config.save(app_ctx.config_path)
    app_ctx.db.initialize()
    console.print("[green]COMMTRACK initialized.[/green]")
    console.print(f"Database: {app_ctx.db.path}")
    console.print(f"Config: {config_path}")
    console.print(f"Default currency: {app_ctx.config.default_currency}")


@app.command()
@handle_errors
def tui(ctx: typer.Context) -> None:
    """Open the full-screen interface."""
    from commtrack.tui.app import run_tui

    app_ctx: AppContext = ctx.obj
    run_tui(app_ctx.db, app_ctx.config, app_ctx.config_path)


@app.command()
def version() -> None:
    """Show the version."""
    typer.echo(f"COMMTRACK {__version__}")


@add_app.command("commission")
@handle_errors
def add_commission(
    ctx: typer.Context,
    title: str = typer.Option(..., "--title", "-t", help="Order title."),
    client: str | None = typer.Option(None, "--client", "-c", help="Client ID or name."),
    price: str = typer.Option("0", "--price", "-p", help="Price, e.g. 5000 or 5000.50."),
    currency: str | None = typer.Option(None, "--currency", help="Order currency."),
    due: str | None = typer.Option(
        None, "--due", "-d", help="Exact deadline: 2026-12-05 or 2026-12-05 18:00."
    ),
    days: int | None = typer.Option(None, "--days", help="Term in days from order creation."),
    status: str = typer.Option("inquiry", "--status", "-s", help="Order status."),
    description: str = typer.Option("", "--description", help="Description."),
    notes: str = typer.Option("", "--notes", help="Notes."),
    param: list[str] | None = typer.Option(None, "--param", "-P", help="Parameter key=value."),
    start: str | None = typer.Option(None, "--start", help="Start date."),
) -> None:
    """Add a commission."""
    service = _service(ctx)
    currency_code = _currency(service, currency)
    if days is not None and due is not None:
        raise ValidationError("Choose either a term in days or an exact date, not both.")
    if days is not None:
        deadline_days = days
        deadline_date = None
        deadline_time = None
    else:
        deadline_days = None
        deadline_date, deadline_time = parse_deadline(due)
    params = parse_params("\n".join(param or []))
    order = service.add_commission(
        title,
        client_id=_client_id(service, client),
        price_minor=_money_input(price, currency_code),
        currency=currency_code,
        deadline_date=deadline_date,
        deadline_time=deadline_time,
        deadline_days=deadline_days,
        status=status,
        description=description,
        params=params,
        notes=notes,
        start_date=start,
    )
    console.print(f"[green]Commission #{order.id} created.[/green]")
    _show_order(service, order)


@ych_app.command("new")
@handle_errors
def ych_new(
    ctx: typer.Context,
    title: str = typer.Argument(..., help="YCH project title."),
    price: str = typer.Option("0", "--price", "-p", help="Base slot price."),
    currency: str | None = typer.Option(None, "--currency", help="Project currency."),
    slots: int = typer.Option(0, "--slots", "-n", help="Number of slots."),
    description: str = typer.Option("", "--description", help="Description."),
    auto_slots: bool = typer.Option(
        True, "--auto-slots/--no-auto-slots", help="Create slots immediately."
    ),
) -> None:
    """Create a YCH project."""
    service = _service(ctx)
    currency_code = _currency(service, currency)
    project = service.add_ych_project(
        title,
        base_price_minor=_money_input(price, currency_code),
        currency=currency_code,
        slots_total=slots,
        description=description,
        auto_create_slots=auto_slots and slots > 0,
    )
    console.print(f"[green]YCH project #{project.id} created.[/green]")
    _show_project(service, project)


@ych_app.command("list")
@handle_errors
def ych_list(
    ctx: typer.Context,
    all_projects: bool = typer.Option(False, "--all", help="Show archived."),
    search: str | None = typer.Option(None, "--search", help="Search by title."),
    as_json: bool = typer.Option(False, "--json", help="JSON output."),
) -> None:
    """List YCH projects."""
    service = _service(ctx)
    projects = service.list_ych_projects(include_archived=all_projects, search=search)
    if as_json:
        _print_json([project_to_dict(project) for project in projects])
    elif not projects:
        console.print("[dim]No YCH projects.[/dim]")
    else:
        console.print(_project_table(projects))


@ych_app.command("show")
@handle_errors
def ych_show(
    ctx: typer.Context,
    project_id: int = typer.Argument(..., help="YCH project ID."),
    as_json: bool = typer.Option(False, "--json", help="JSON output."),
) -> None:
    """Show a YCH project and its slots."""
    service = _service(ctx)
    _show_project(service, service.get_ych_project(project_id), as_json)


@ych_app.command("add-slot")
@handle_errors
def ych_add_slot(
    ctx: typer.Context,
    project_id: int = typer.Argument(..., help="YCH project ID."),
    slot: int | None = typer.Option(
        None, "--slot", "-n", help="Slot number; defaults to the next one."
    ),
    client: str | None = typer.Option(None, "--client", "-c", help="Client ID or name."),
    title: str | None = typer.Option(None, "--title", "-t", help="Slot title."),
    price: str | None = typer.Option(None, "--price", "-p", help="Slot price."),
    due: str | None = typer.Option(
        None, "--due", "-d", help="Exact slot deadline: 2026-12-05 or 2026-12-05 18:00."
    ),
    days: int | None = typer.Option(None, "--days", help="Term in days from slot creation."),
    status: str | None = typer.Option(None, "--status", "-s", help="Slot status."),
    description: str = typer.Option("", "--description", help="Description."),
    notes: str = typer.Option("", "--notes", help="Notes."),
    param: list[str] | None = typer.Option(None, "--param", "-P", help="Parameter key=value."),
) -> None:
    """Add a slot to a YCH project."""
    service = _service(ctx)
    project = service.get_ych_project(project_id)
    price_minor = _money_input(price, project.currency) if price is not None else None
    if days is not None and due is not None:
        raise ValidationError("Choose either a term in days or an exact date, not both.")
    if days is not None:
        deadline_days = days
        deadline_date = None
        deadline_time = None
    else:
        deadline_days = None
        deadline_date, deadline_time = parse_deadline(due)
    order = service.add_ych_slot(
        project_id,
        slot_number=slot,
        client_id=_client_id(service, client),
        title=title,
        price_minor=price_minor,
        deadline_date=deadline_date,
        deadline_time=deadline_time,
        deadline_days=deadline_days,
        status=status,
        description=description,
        params=parse_params("\n".join(param or [])),
        notes=notes,
    )
    console.print(f"[green]Slot #{order.slot_number} added (order #{order.id}).[/green]")
    _show_order(service, order)


@ych_app.command("archive")
@handle_errors
def ych_archive(
    ctx: typer.Context,
    project_id: int = typer.Argument(..., help="YCH project ID."),
) -> None:
    """Archive a YCH project."""
    service = _service(ctx)
    service.archive_ych_project(project_id)
    console.print(f"[green]YCH project #{project_id} archived.[/green]")


@ych_app.command("restore")
@handle_errors
def ych_restore(
    ctx: typer.Context,
    project_id: int = typer.Argument(..., help="YCH project ID."),
) -> None:
    """Restore a YCH project from the archive."""
    service = _service(ctx)
    service.update_ych_project(project_id, status="open")
    console.print(f"[green]YCH project #{project_id} restored from the archive.[/green]")


@app.command("list")
@handle_errors
def list_orders(
    ctx: typer.Context,
    kind: str | None = typer.Option(None, "--type", help="commission or ych."),
    project: int | None = typer.Option(None, "--project", help="YCH project ID."),
    status: str | None = typer.Option(
        None, "--status", help="Status or several comma-separated values."
    ),
    client: str | None = typer.Option(None, "--client", help="Client ID or name."),
    overdue: bool = typer.Option(False, "--overdue", help="Only overdue."),
    due: int | None = typer.Option(None, "--due", help="Deadline within the next N days."),
    all_orders: bool = typer.Option(False, "--all", help="Show archived."),
    search: str | None = typer.Option(None, "--search", help="Search by title/client."),
    sort: str = typer.Option(
        "deadline", "--sort", help="deadline, created, price, client, status."
    ),
    as_json: bool = typer.Option(False, "--json", help="JSON output."),
) -> None:
    """List orders."""
    service = _service(ctx)
    client_id = _client_id(service, client) if client else None
    orders = service.list_orders(
        kind=kind,
        project_id=project,
        status=status,
        client_id=client_id,
        overdue=overdue,
        due_days=due,
        include_archived=all_orders,
        search=search,
        sort=sort,
    )
    if as_json:
        _print_json([order_to_dict(order) for order in orders])
    elif not orders:
        console.print("[dim]No orders.[/dim]")
    else:
        console.print(_order_table(orders, service.config))


@app.command()
@handle_errors
def show(
    ctx: typer.Context,
    order_id: int = typer.Argument(..., help="Order ID."),
    as_json: bool = typer.Option(False, "--json", help="JSON output."),
) -> None:
    """Show an order."""
    service = _service(ctx)
    _show_order(service, service.get_order(order_id), as_json)


@app.command()
@handle_errors
def edit(
    ctx: typer.Context,
    order_id: int = typer.Argument(..., help="Order ID."),
    title: str | None = typer.Option(None, "--title", "-t"),
    client: str | None = typer.Option(None, "--client", "-c"),
    price: str | None = typer.Option(None, "--price", "-p"),
    currency: str | None = typer.Option(None, "--currency"),
    due: str | None = typer.Option(None, "--due", "-d", help="Exact deadline or '-' to clear."),
    days: int | None = typer.Option(None, "--days", help="Term in days from order creation."),
    status: str | None = typer.Option(None, "--status", "-s"),
    description: str | None = typer.Option(None, "--description"),
    notes: str | None = typer.Option(None, "--notes"),
    param: list[str] | None = typer.Option(None, "--param", "-P", help="New set of parameters."),
    archive: bool = typer.Option(False, "--archive", help="Archive."),
    restore: bool = typer.Option(False, "--restore", help="Restore from the archive."),
) -> None:
    """Edit an order."""
    service = _service(ctx)
    order = service.get_order(order_id)
    updates: dict[str, Any] = {}
    if title is not None:
        updates["title"] = title
    if client is not None:
        updates["client_id"] = _client_id(service, client)
    if price is not None:
        updates["price_minor"] = _money_input(price, currency or order.currency)
    if currency is not None:
        updates["currency"] = normalize_currency(currency)
    if due is not None and days is not None:
        raise ValidationError("Choose either a term in days or an exact date, not both.")
    if days is not None:
        updates["deadline_days"] = days
    elif due is not None:
        updates["deadline_days"] = None
        updates["deadline_date"], updates["deadline_time"] = parse_deadline(due)
    if status is not None:
        updates["status"] = status
    if description is not None:
        updates["description"] = description
    if notes is not None:
        updates["notes"] = notes
    if param is not None:
        updates["params"] = parse_params("\n".join(param))
    if archive:
        updates["archived"] = True
    if restore:
        updates["archived"] = False
    if not updates:
        raise ValidationError("No changes specified.")
    updated = service.update_order(order_id, **updates)
    console.print(f"[green]Order #{updated.id} updated.[/green]")
    _show_order(service, updated)


@app.command()
@handle_errors
def status(
    ctx: typer.Context,
    order_id: int = typer.Argument(..., help="Order ID."),
    new_status: str = typer.Argument(..., help="New status."),
) -> None:
    """Change an order status."""
    service = _service(ctx)
    order = service.set_status(order_id, new_status)
    console.print(f"[green]Order #{order.id} status: {order.status_label}.[/green]")


@app.command()
@handle_errors
def due(
    ctx: typer.Context,
    order_id: int = typer.Argument(..., help="Order ID."),
    date_value: str | None = typer.Argument(None, help="Exact date/time or '-' to clear."),
    days: int | None = typer.Option(None, "--days", help="Term in days from order creation."),
) -> None:
    """Set an order deadline."""
    service = _service(ctx)
    if days is not None and date_value is not None:
        raise ValidationError("Choose either a term in days or an exact date, not both.")
    if days is not None:
        order = service.update_order(order_id, deadline_days=days)
    elif date_value is not None:
        deadline_date, deadline_time = parse_deadline(date_value)
        order = service.update_order(
            order_id,
            deadline_days=None,
            deadline_date=deadline_date,
            deadline_time=deadline_time,
        )
    else:
        raise ValidationError("Specify a date or a number of days.")
    deadline_text = format_deadline(order.deadline_date, order.deadline_time)
    suffix = (
        f" · {deadline_days_label(order.deadline_days)} from creation"
        if order.deadline_days is not None
        else ""
    )
    console.print(f"[green]Order #{order.id} deadline: {deadline_text}{suffix}.[/green]")


@app.command()
@handle_errors
def pay(
    ctx: typer.Context,
    order_id: int = typer.Argument(..., help="Order ID."),
    amount: str = typer.Argument(..., help="Payment amount."),
    method: str = typer.Option("other", "--method", "-m", help="Payment method."),
    paid_at: str | None = typer.Option(None, "--date", help="Payment date."),
    note: str = typer.Option("", "--note", help="Comment."),
) -> None:
    """Add a payment."""
    service = _service(ctx)
    order = service.get_order(order_id)
    payment = service.add_payment(
        order_id,
        _money_input(amount, order.currency),
        paid_at=paid_at,
        method=method,
        note=note,
    )
    updated = service.get_order(order_id)
    console.print(
        f"[green]Payment {format_money(payment.amount_minor, payment.currency)} "
        f"added to order #{order_id}.[/green]"
    )
    console.print(
        f"Paid: {format_money(updated.paid_minor, updated.currency)} · "
        f"remaining: {format_money(updated.balance_minor, updated.currency)}"
    )


@app.command()
@handle_errors
def today(
    ctx: typer.Context,
    as_json: bool = typer.Option(False, "--json", help="JSON output."),
) -> None:
    """Deadlines and today's summary."""
    _show_dashboard(_service(ctx), as_json)


@app.command()
@handle_errors
def stats(
    ctx: typer.Context,
    month: str | None = typer.Option(None, "--month", "-m", help="Month YYYY-MM."),
    kind: str | None = typer.Option(None, "--type", help="commission or ych."),
    currency: str | None = typer.Option(None, "--currency", help="Currency."),
    as_json: bool = typer.Option(False, "--json", help="JSON output."),
) -> None:
    """Earnings by month and currency."""
    service = _service(ctx)
    if month:
        parse_month(month)
    report = service.earnings_report(month=month, kind=kind, currency=currency)
    _show_stats(report, as_json)


@app.command()
@handle_errors
def export(
    ctx: typer.Context,
    format: str = typer.Option("json", "--format", "-f", help="json or csv."),
    output: Path | None = typer.Option(None, "--output", "-o", help="File or directory."),
) -> None:
    """Export data."""
    service = _service(ctx)
    fmt = format.lower()
    if fmt == "json":
        if output is None:
            typer.echo(service.export_json())
        else:
            path = service.export_json(output)
            console.print(f"[green]JSON exported: {path}[/green]")
    elif fmt == "csv":
        target = output or Path.cwd() / f"commtrack-export-{date.today():%Y%m%d}"
        path = service.export_csv(target)
        console.print(f"[green]CSV exported: {path}[/green]")
    else:
        raise ValidationError("Format must be json or csv.")


@app.command()
@handle_errors
def backup(
    ctx: typer.Context,
    output: Path | None = typer.Option(None, "--output", "-o", help="Backup path."),
) -> None:
    """Back up the database."""
    path = _service(ctx).backup(output)
    console.print(f"[green]Backup: {path}[/green]")


@app.command()
@handle_errors
def check(
    ctx: typer.Context,
    notify: bool = typer.Option(False, "--notify", help="Send a notify-send notification."),
) -> None:
    """Check deadlines for cron/systemd."""
    service = _service(ctx)
    if notify:
        message, sent = notify_due(service)
        console.print(message)
        if not sent:
            console.print(
                "[dim]notify-send was not found; the message was printed to the terminal.[/dim]"
            )
    else:
        dashboard = service.dashboard()
        console.print(
            f"Overdue: {len(dashboard.overdue)} · today: {len(dashboard.today)} · "
            f"upcoming {dashboard.due_soon_days} days: {len(dashboard.soon)}"
        )
        for title, orders in (
            ("Overdue", dashboard.overdue),
            ("Today", dashboard.today),
            ("Upcoming", dashboard.soon),
        ):
            if orders:
                console.print(f"\n[bold]{title}[/bold]")
                console.print(_order_table(orders, service.config))


@client_app.command("add")
@handle_errors
def client_add(
    ctx: typer.Context,
    name: str = typer.Option(..., "--name", "-n", help="Client name."),
    telegram: str | None = typer.Option(None, "--telegram", help="Telegram username."),
    discord: str | None = typer.Option(None, "--discord", help="Discord username or ID."),
    notes: str = typer.Option("", "--notes", help="Note."),
) -> None:
    """Add a client."""
    service = _service(ctx)
    contacts: list[dict[str, Any]] = []
    if telegram:
        contacts.append({"platform": "telegram", "handle": telegram, "is_primary": True})
    if discord:
        contacts.append({"platform": "discord", "handle": discord, "is_primary": not telegram})
    client = service.add_client(name, notes=notes, contacts=contacts)
    console.print(f"[green]Client #{client.id} created.[/green]")
    _show_client(client)


@client_app.command("list")
@handle_errors
def client_list(
    ctx: typer.Context,
    all_clients: bool = typer.Option(False, "--all", help="Show archived."),
    search: str | None = typer.Option(None, "--search", help="Search by name."),
    as_json: bool = typer.Option(False, "--json", help="JSON output."),
) -> None:
    """List clients."""
    service = _service(ctx)
    clients = service.list_clients(include_archived=all_clients, search=search)
    if as_json:
        _print_json([client_to_dict(client) for client in clients])
    elif not clients:
        console.print("[dim]No clients.[/dim]")
    else:
        console.print(_client_table(clients))


@client_app.command("show")
@handle_errors
def client_show(
    ctx: typer.Context,
    client: str = typer.Argument(..., help="Client ID or name."),
    as_json: bool = typer.Option(False, "--json", help="JSON output."),
) -> None:
    """Show a client."""
    service = _service(ctx)
    _show_client(service.resolve_client(client), as_json)


@client_app.command("edit")
@handle_errors
def client_edit(
    ctx: typer.Context,
    client: str = typer.Argument(..., help="Client ID or name."),
    name: str | None = typer.Option(None, "--name", "-n"),
    notes: str | None = typer.Option(None, "--notes"),
    archive: bool = typer.Option(False, "--archive"),
    restore: bool = typer.Option(False, "--restore"),
) -> None:
    """Edit a client."""
    service = _service(ctx)
    resolved = service.resolve_client(client)
    archived = True if archive else False if restore else None
    updated = service.update_client(resolved.id, name=name, notes=notes, archived=archived)
    console.print(f"[green]Client #{updated.id} updated.[/green]")
    _show_client(updated)


@client_app.command("contact-add")
@handle_errors
def client_contact_add(
    ctx: typer.Context,
    client: str = typer.Argument(..., help="Client ID or name."),
    platform: str = typer.Option("telegram", "--platform", help="telegram or discord."),
    handle: str = typer.Option(..., "--handle", help="Username, ID, or URL."),
    url: str | None = typer.Option(None, "--url", help="Profile URL."),
    primary: bool = typer.Option(False, "--primary", help="Make primary."),
    note: str = typer.Option("", "--note"),
) -> None:
    """Add a client contact."""
    service = _service(ctx)
    resolved = service.resolve_client(client)
    contact = service.add_contact(resolved.id, platform, handle, url, primary, note)
    console.print(f"[green]Contact #{contact.id} added.[/green]")
    console.print(rich_contact(contact))


@client_app.command("contact-remove")
@handle_errors
def client_contact_remove(
    ctx: typer.Context,
    contact_id: int = typer.Argument(..., help="Contact ID."),
) -> None:
    """Delete a contact."""
    _service(ctx).remove_contact(contact_id)
    console.print(f"[green]Contact #{contact_id} deleted.[/green]")


if __name__ == "__main__":
    app()
