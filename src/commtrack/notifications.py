from __future__ import annotations

import shutil
import subprocess

from commtrack.i18n import plural_days, tr
from commtrack.models import Dashboard, Order
from commtrack.services import CommTrack
from commtrack.validation import format_deadline


def _order_line(order: Order) -> str:
    deadline = format_deadline(order.deadline_date, order.deadline_time)
    client = f" · {order.client_name}" if order.client_name else ""
    return f"#{order.id} {order.title}{client} — {deadline}"


def build_message(dashboard: Dashboard) -> str:
    lines: list[str] = []
    if dashboard.overdue:
        lines.append(tr("Overdue: {count}", count=len(dashboard.overdue)))
        lines.extend(f"  {_order_line(order)}" for order in dashboard.overdue[:5])
    if dashboard.today:
        lines.append(tr("Today: {count}", count=len(dashboard.today)))
        lines.extend(f"  {_order_line(order)}" for order in dashboard.today[:5])
    if dashboard.soon:
        lines.append(
            tr(
                "Upcoming {days}: {count}",
                days=plural_days(dashboard.due_soon_days),
                count=len(dashboard.soon),
            )
        )
        lines.extend(f"  {_order_line(order)}" for order in dashboard.soon[:5])
    if not lines:
        return tr("No overdue or upcoming deadlines.")
    return "\n".join(lines)


def notify_due(service: CommTrack) -> tuple[str, bool]:
    dashboard = service.dashboard()
    message = build_message(dashboard)
    if not shutil.which("notify-send"):
        return message, False
    title = "COMMTRACK"
    if dashboard.overdue:
        title += f" · {tr('Overdue')}: {len(dashboard.overdue)}"
    elif dashboard.today:
        title += f" · {tr('Today')}: {len(dashboard.today)}"
    elif dashboard.soon:
        title += f" · {tr('Upcoming')}: {len(dashboard.soon)}"
    else:
        title += f" · {tr('all clear')}"
    try:
        subprocess.run(
            ["notify-send", "--app-name=COMMTRACK", "--urgency=normal", title, message],
            check=False,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return message, False
    return message, True
