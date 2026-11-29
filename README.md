# COMMTRACK

Локальная утилита для учёта коммишек, YCH-заказов, дедлайнов, контактов заказчиков и заработка. Работает в терминале: полноэкранный TUI и CLI. Данные хранятся только на компьютере в SQLite.

## Возможности

- Коммишки и YCH разделены по типам.
- YCH-проект содержит несколько слотов: свободных или закреплённых за заказчиками.
- Заказчики с несколькими контактами Telegram и Discord.
- Контакты кликабельны в CLI; в TUI есть кнопки открытия и копирования.
- Дедлайны с датой и необязательным временем, просроченные и ближайшие подсвечиваются.
- Параметры заказа в формате `ключ=значение`.
- Оплаты частями, депозиты, доплаты; остаток и переплата считаются автоматически.
- Несколько валют без конвертации: итоги отдельно по RUB, USD, EUR и другим кодам.
- Дашборд, поиск, фильтры, статистика по месяцам и типам заказов.
- Экспорт JSON/CSV, резервные копии SQLite.
- Опциональные уведомления `notify-send` для cron/systemd.

## Установка

Требуется Python 3.11+.

```bash
cd ~/devel/commtrack
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/commtrack init
```

Или через pipx:

```bash
pipx install --editable ~/devel/commtrack
commtrack init
```

`init` создаёт базу и конфиг. По умолчанию используется RUB, горизонт ближайших дедлайнов — 3 дня.

```bash
commtrack init --currency USD --due-days 5
```

## Запуск

```bash
commtrack          # открывает TUI
commtrack tui      # тоже TUI
commtrack --help   # список команд
```

Данные:

- база: `~/.local/share/commtrack/commtrack.db`
- конфиг: `~/.config/commtrack/config.toml`
- резервные копии: `~/.local/share/commtrack/backups/`

Пути можно переопределить через `--db` и `--config`, а также переменные окружения `COMMTRACK_DB`, `COMMTRACK_CONFIG`, `COMMTRACK_DATA_DIR`, `COMMTRACK_CONFIG_DIR`.

## TUI

Разделы: **Дашборд**, **Коммишки**, **YCH**, **Заказчики**, **Заработок**.

- `a` — добавить в текущем разделе
- `r` — обновить данные
- `?` — справка
- `q` — выход
- `Ctrl+S` — настройки
- `Ctrl+E` — экспорт

Клик по строке таблицы открывает карточку заказа или заказчика. В карточке заказа можно изменить параметры, статус, дедлайн, добавить/изменить/удалить оплату, архивировать или удалить заказ. В карточке заказчика — управлять контактами и открывать связанные заказы. Флажок «Показывать архив» в разделах коммишек, YCH и заказчиков открывает архивные записи для восстановления.

## CLI-примеры

```bash
commtrack client add --name "Alice" --telegram alice --discord 123456789

commtrack add commission \
  --title "Portrait" \
  --client 1 \
  --price 5000 \
  --due 2026-12-05 \
  --param "size=A4" \
  --param "NSFW=no"

commtrack ych new "YCH Autumn" --price 3000 --slots 4 --due 2026-12-20
commtrack ych add-slot 1 --slot 2 --client 1 --due 2026-12-18 --status reserved

commtrack list --type ych --overdue
commtrack show 1
commtrack pay 1 2500 --method card
commtrack status 1 in_progress
commtrack due 1 "2026-12-05 18:00"
commtrack today
commtrack stats --month 2026-11
commtrack export --format json --output ~/commtrack-export.json
commtrack backup
```

Дедлайны можно указывать как `2026-12-05`, `05.12.2026`, `2026-12-05 18:00`, `today`, `tomorrow`, `+7d`.

## Фоновые уведомления

```bash
commtrack check --notify
```

Команда подходит для cron или systemd-таймера. Если `notify-send` не установлен, сообщение выводится в терминал. TUI показывает напоминания при запуске.

Пример systemd timer:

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

## Разработка

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/ruff check .
.venv/bin/pytest
```

Структура:

```text
src/commtrack/
├── cli.py          # Typer CLI
├── db.py           # SQLite и миграции
├── models.py       # доменные модели
├── services.py     # бизнес-логика, общая для CLI и TUI
├── validation.py   # деньги, даты, контакты
├── notifications.py
└── tui/            # Textual: app, panes, forms, details
```

Бизнес-логика не зависит от Textual или Typer. Это позволяет позже добавить FastAPI и Vite-фронтенд без переписывания ядра.
