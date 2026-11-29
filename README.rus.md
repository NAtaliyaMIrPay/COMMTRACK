# COMMTRACK

[English](README.md) | [Русский](README.rus.md)

[![CI](https://github.com/NAtaliyaMIrPay/COMMTRACK/actions/workflows/ci.yml/badge.svg)](https://github.com/NAtaliyaMIrPay/COMMTRACK/actions/workflows/ci.yml)

Локальная утилита для учёта коммишек, YCH-заказов, дедлайнов, контактов заказчиков и заработка. Работает в терминале: полноэкранный TUI и CLI. Данные хранятся только на компьютере в SQLite.

## Возможности

- Коммишки и YCH разделены по типам.
- YCH-проект содержит несколько слотов: свободных или закреплённых за заказчиками.
- Заказчики с несколькими контактами Telegram и Discord.
- Быстрое создание заказчика прямо из формы коммишки или YCH-слота.
- Кнопки TG/DS в строках коммишек, слотов и заказчиков, если у клиента есть соответствующий контакт.
- Контакты кликабельны в CLI; в TUI есть кнопки открытия и копирования.
- Дедлайны у коммишек и каждого YCH-слота: срок от даты добавления или точная дата.
- Свободный YCH-слот не имеет дедлайна; при бронировании применяется выбранный срок или срок по умолчанию.
- Просроченные и ближайшие дедлайны подсвечиваются.
- Параметры заказа в формате `ключ=значение`.
- Оплаты частями, депозиты, доплаты; остаток и переплата считаются автоматически.
- Несколько валют без конвертации: итоги отдельно по RUB, USD, EUR и другим кодам.
- Дашборд, поиск, фильтры, статистика по месяцам и типам заказов.
- Экспорт JSON/CSV, резервные копии SQLite.
- Опциональные уведомления `notify-send` для cron/systemd.
- TUI на русском и английском; CLI пока только на английском. Язык определяется автоматически или задаётся вручную.

## Установка

Требуется Python 3.11+.

```bash
git clone https://github.com/NAtaliyaMIrPay/COMMTRACK.git
cd COMMTRACK
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/commtrack init
```

Или через pipx из клонированного репозитория:

```bash
pipx install --editable .
commtrack init
```

`init` создаёт базу и конфиг. По умолчанию используется RUB, горизонт ближайших дедлайнов — 3 дня, срок по умолчанию — 14 дней, язык определяется автоматически.

```bash
commtrack init --currency USD --due-days 5 --default-deadline-days 10 --language ru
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

Пути можно переопределить через `--db` и `--config`, а также переменные окружения `COMMTRACK_DB`, `COMMTRACK_CONFIG`, `COMMTRACK_DATA_DIR`, `COMMTRACK_CONFIG_DIR`. Язык интерфейса можно переопределить через `COMMTRACK_LANG=en` или `COMMTRACK_LANG=ru`.

## TUI

TUI доступен на русском и английском; CLI пока только на английском.
Язык TUI задаётся в конфиге (`language = "auto"`, `"en"` или `"ru"`),
переменной окружения `COMMTRACK_LANG` или в настройках. `auto` следует системной локали; смена языка в настройках
применяется после перезапуска.

Разделы: **Дашборд**, **Коммишки**, **YCH**, **Заказчики**, **Заработок**.

- `a` — добавить в текущем разделе
- `r` — обновить данные
- `?` — справка
- `q` — выход
- `Ctrl+S` — настройки
- `Ctrl+E` — экспорт

Клик по строке таблицы открывает карточку заказа или заказчика. В карточке заказа можно изменить параметры, статус, дедлайн, добавить/изменить/удалить оплату, архивировать или удалить заказ. В карточке заказчика — управлять контактами и открывать связанные заказы. Флажок «Показывать архив» в разделах коммишек, YCH и заказчиков открывает архивные записи для восстановления.

В формах коммишки и YCH-слота рядом с выбором заказчика есть кнопка **«+ Новый»**. Она открывает быструю форму: имя, Telegram, Discord и заметка. Заказчик сразу создаётся и выбирается в текущей форме; введённые данные заказа не теряются. В YCH-слоте создание заказчика автоматически переводит слот в «Забронирован» и показывает дедлайн. Под полями контактов показывается предпросмотр ссылок: Telegram — `https://t.me/username`, Discord — ссылка по числовому ID или подсказка о копировании username.

В строках коммишек, YCH-слотов и заказчиков есть кликабельные пилюли **TG** и **DS**. Они появляются только при наличии соответствующего контакта. Клик по TG открывает Telegram, клик по DS открывает профиль по числовому ID или копирует username. Клик по остальным ячейкам сохраняет прежнее поведение.

Дедлайн в TUI выбирается одним из способов:

- срок от даты создания: 1, 3, 7, 14, 30, 60, 90 дней или свой срок;
- точная дата и время;
- без дедлайна.

Для свободного YCH-слота поле дедлайна скрыто. При бронировании слот получает выбранный срок; если срок не указан, используется значение из настроек. Если вернуть слот в «Свободен», дедлайн очищается.

## CLI-примеры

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

Для коммишек и YCH-слотов доступны два режима:

- `--days N` — срок в днях от даты создания заказа или слота;
- `--due DATE` — точная дата (`2026-12-05`, `05.12.2026`, `2026-12-05 18:00`).

`--days` и `--due` взаимоисключающие. `commtrack due ID -` очищает дедлайн. Свободный YCH-слот не может иметь дедлайн; сначала забронируйте его.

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
├── i18n.py         # строки интерфейса на английском и русском
├── models.py       # доменные модели
├── services.py     # бизнес-логика, общая для CLI и TUI
├── validation.py   # деньги, даты, сроки, контакты
├── notifications.py
└── tui/            # Textual: app, panes, forms, details, deadline editor
```

Бизнес-логика не зависит от Textual или Typer. Это позволяет позже добавить FastAPI и Vite-фронтенд без переписывания ядра.


## Миграция дедлайнов

При обновлении старой базы COMMTRACK автоматически создаёт backup и переносит дедлайн YCH-проекта в несвободные слоты без собственного дедлайна. Затем поля дедлайна проекта удаляются из схемы. Свободные слоты остаются без дедлайна — по новой модели он появляется при бронировании.

## Лицензия

COMMTRACK распространяется по **FURLS 1.0** (`LicenseRef-FURLS-1.0`) — source-available, community-scoped, strongly reciprocal. Это не OSI open-source и не FSF free software; лицензия несовместима с GPL/AGPL.

- Полный текст: [LICENSE.md](LICENSE.md)
- Deed Roll и атрибуция: [NOTICE.md](NOTICE.md)
- Лицензии зависимостей: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

Сторонние библиотеки остаются под своими лицензиями и не покрываются FURLS 1.0.
