# COMMTRACK

[English](README.md) | [Русский](README.rus.md)

[![CI](https://github.com/NAtaliyaMIrPay/COMMTRACK/actions/workflows/ci.yml/badge.svg)](https://github.com/NAtaliyaMIrPay/COMMTRACK/actions/workflows/ci.yml)

A local terminal utility for tracking art commissions, YCH orders, deadlines, client contacts, and earnings. It runs in the terminal with a full-screen TUI and a CLI. All data stays on your computer in SQLite.

## Features

- Commissions and YCH orders are tracked separately.
- A YCH project contains multiple slots: open or assigned to clients.
- Clients can have multiple Telegram and Discord contacts.
- Create a client directly from a commission or YCH slot form.
- TG/DS buttons in commission, slot, and client rows when the client has the matching contact.
- Contacts are clickable in the CLI; the TUI has open and copy actions.
- Deadlines for commissions and each YCH slot: a term from the creation date or an exact date.
- Open YCH slots have no deadline; booking applies the selected term or the default term.
- Overdue and upcoming deadlines are highlighted.
- Order parameters in `key=value` format.
- Partial payments, deposits, and top-ups; remaining balance and overpayment are calculated automatically.
- Multiple currencies without conversion: totals are shown separately for RUB, USD, EUR, and other codes.
- Dashboard, search, filters, and statistics by month and order type.
- JSON/CSV export and SQLite backups.
- Optional `notify-send` notifications for cron/systemd.
- English and Russian TUI; the CLI is currently English-only. Language can be auto-detected or set explicitly.

## Installation

Requires Python 3.11+.

```bash
git clone https://github.com/NAtaliyaMIrPay/COMMTRACK.git
cd COMMTRACK
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/commtrack init
```

Or with pipx from the cloned repository:

```bash
pipx install --editable .
commtrack init
```

`init` creates the database and config. Defaults: RUB, a 3-day upcoming deadline horizon, a 14-day default term, and auto language detection.

```bash
commtrack init --currency USD --due-days 5 --default-deadline-days 10 --language en
```

## Running

```bash
commtrack          # opens the TUI
commtrack tui      # also opens the TUI
commtrack --help   # list commands
```

Data:

- database: `~/.local/share/commtrack/commtrack.db`
- config: `~/.config/commtrack/config.toml`
- backups: `~/.local/share/commtrack/backups/`

Paths can be overridden with `--db` and `--config`, as well as the `COMMTRACK_DB`, `COMMTRACK_CONFIG`, `COMMTRACK_DATA_DIR`, and `COMMTRACK_CONFIG_DIR` environment variables. Use `COMMTRACK_LANG=en` or `COMMTRACK_LANG=ru` to override the interface language.

## TUI

The TUI is available in English and Russian; the CLI is currently English-only.
The TUI language is selected with `language = "auto"`, `"en"`, or `"ru"` in the
config, with the `COMMTRACK_LANG` environment variable, or in Settings. `auto` follows the system locale; changing
the language in Settings takes effect after restart.

Sections: **Dashboard**, **Commissions**, **YCH**, **Clients**, **Earnings**.

- `a` — add in the current section
- `r` — refresh data
- `?` — help
- `q` — quit
- `Ctrl+S` — settings
- `Ctrl+E` — export

Clicking a table row opens the order or client details. In order details you can change parameters, status, and deadline; add, edit, or delete a payment; archive or delete the order. In client details you can manage contacts and open related orders. The **Show archived** checkbox in Commissions, YCH, and Clients reveals archived records for restoration.

In commission and YCH-slot forms, the **+ New** button next to client selection opens a quick form: name, Telegram, Discord, and note. The client is created and selected in the current form; entered order data is preserved. In a YCH slot, creating a client automatically moves the slot to **Reserved** and shows the deadline. A link preview is shown under the contact fields: Telegram — `https://t.me/username`; Discord — a link for a numeric ID or a hint that the username will be copied.

Commission, YCH-slot, and client rows have clickable **TG** and **DS** pills. They appear only when the matching contact exists. Clicking TG opens Telegram; clicking DS opens the profile for a numeric ID or copies the username. Clicking other cells keeps the previous behavior.

The TUI deadline can be set in one of the following ways:

- a term from the creation date: 1, 3, 7, 14, 30, 60, 90 days or a custom term;
- an exact date and time;
- no deadline.

For an open YCH slot, the deadline field is hidden. On booking, the slot gets the selected term; if no term is specified, the value from settings is used. Returning the slot to **Open** clears the deadline.

## CLI examples

```bash
commtrack client add --name "Alice" --telegram alice --discord 123456789

commtrack add commission \
  --title "Portrait" \
  --client 1 \
  --price 5000 \
  --days 14 \
  --param "size=A4" \
  --param "NSFW=no"

commtrack ych new "YCH Autumn" --price 3000 --slots 4
commtrack ych add-slot 1 --slot 2 --client 1 --days 10 --status reserved

commtrack list --type ych --overdue
commtrack show 1
commtrack pay 1 2500 --method card
commtrack status 1 in_progress
commtrack due 1 "2026-12-05 18:00"
commtrack due 1 --days 7
commtrack today
commtrack stats --month 2026-11
commtrack export --format json --output ~/commtrack-export.json
commtrack backup
```

Two modes are available for commissions and YCH slots:

- `--days N` — term in days from the order or slot creation date;
- `--due DATE` — exact date (`2026-12-05`, `05.12.2026`, `2026-12-05 18:00`).

`--days` and `--due` are mutually exclusive. `commtrack due ID -` clears the deadline. An open YCH slot cannot have a deadline; book it first.

## Background notifications

```bash
commtrack check --notify
```

The command is suitable for cron or a systemd timer. If `notify-send` is not installed, the message is printed to the terminal. The TUI shows reminders on startup.

Example systemd timer:

```ini
# ~/.config/systemd/user/commtrack-check.service
[Unit]
Description=COMMTRACK deadline check

[Service]
Type=oneshot
ExecStart=%h/.local/bin/commtrack check --notify

# ~/.config/systemd/user/commtrack-check.timer
[Unit]
Description=Check COMMTRACK deadlines

[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
```

```bash
systemctl --user enable --now commtrack-check.timer
```

## Development

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/ruff check .
.venv/bin/pytest
```

Structure:

```text
src/commtrack/
├── cli.py          # Typer CLI
├── db.py           # SQLite and migrations
├── i18n.py         # English/Russian UI strings
├── models.py       # domain models
├── services.py     # business logic shared by CLI and TUI
├── validation.py   # money, dates, terms, contacts
├── notifications.py
└── tui/            # Textual: app, panes, forms, details, deadline editor
```

Business logic does not depend on Textual or Typer. This makes it possible to add a FastAPI and Vite frontend later without rewriting the core.

## Deadline migration

When upgrading an old database, COMMTRACK automatically creates a backup and moves the YCH project deadline to non-open slots that do not have their own deadline. The project deadline fields are then removed from the schema. Open slots remain without a deadline; under the new model it appears on booking.

## License

COMMTRACK is distributed under **FURLS 1.0** (`LicenseRef-FURLS-1.0`) — source-available, community-scoped, strongly reciprocal. It is not OSI open source and not FSF free software; the license is incompatible with GPL/AGPL.

- Full text: [LICENSE.md](LICENSE.md)
- Deed Roll and attribution: [NOTICE.md](NOTICE.md)
- Dependency licenses: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

Third-party libraries remain under their own licenses and are not covered by FURLS 1.0.
