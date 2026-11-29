# AGENTS.md

Инструкции для агентов, работающих с репозиторием COMMTRACK.

## Что это за проект

COMMTRACK — локальная терминальная утилита для учёта коммишек, YCH-проектов и слотов, дедлайнов, заказчиков, контактов и заработка. Основной интерфейс — Textual TUI, дополнительный — Typer CLI. Данные хранятся в локальной SQLite, сеть не используется.

## Быстрый старт

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

Запуск:

```bash
.venv/bin/commtrack          # TUI
.venv/bin/commtrack --help   # CLI
```

Проверки перед завершением задачи:

```bash
.venv/bin/ruff format --check src tests
.venv/bin/ruff check src tests
.venv/bin/pytest
```

Если менялся формат кода, сначала выполни:

```bash
.venv/bin/ruff format src tests
```

## Архитектура

- `src/commtrack/services.py` — бизнес-логика, общая для CLI и TUI.
- `src/commtrack/models.py` — доменные dataclass-модели.
- `src/commtrack/db.py` — SQLite-схема, миграции, backup.
- `src/commtrack/validation.py` — деньги, даты, сроки, контакты, параметры.
- `src/commtrack/cli.py` — Typer CLI.
- `src/commtrack/tui/` — Textual: экраны, формы, таблицы, детали, редактор дедлайна.
- `src/commtrack/notifications.py` — `notify-send`.
- `src/commtrack/formatting.py` — Rich-представление и пилюли контактов.

Правила:

- Не помещай бизнес-логику в Textual-виджеты или Typer-команды. Всё, что меняет данные, должно идти через `CommTrack`.
- Не дублируй правила расчёта денег, дедлайнов и ссылок между CLI и TUI.
- Сервисы должны оставаться пригодными для будущего FastAPI/Vite-фронтенда: без импортов Textual/Typer внутри сервисного слоя.
- UI на русском, имена кода и commit messages — на английском.
- Не добавляй комментарии без необходимости.
- Не редактируй сгенерированный `src/commtrack.egg-info`.

## Данные и деньги

- Валюта хранится как код ISO (`RUB`, `USD` и т.д.).
- Суммы хранятся в минорных единицах (`price_minor`, `paid_minor`) и форматируются через `validation.format_money`.
- Не используй float для денег.
- Не конвертируй валюты автоматически: отчёты и остатки считаются отдельно по каждой валюте.
- Данные по умолчанию: `~/.local/share/commtrack/commtrack.db`, конфиг: `~/.config/commtrack/config.toml`.
- Для тестов всегда используй `tmp_path` и `Database(tmp_path / "...")`, чтобы не трогать домашнюю базу.
- Переменные окружения для изоляции: `COMMTRACK_DATA_DIR`, `COMMTRACK_CONFIG_DIR`, `COMMTRACK_DB`, `COMMTRACK_CONFIG`.

## Дедлайны

- Дедлайны хранятся только у заказов: коммишек и YCH-слотов.
- У YCH-проекта дедлайна нет.
- `deadline_days` — срок в днях от `created_at`; итоговые `deadline_date`/`deadline_time` сохраняются для сортировки и отчётов.
- `deadline_days = NULL` означает точную дату или отсутствие дедлайна.
- Свободный YCH-слот не имеет дедлайна. При бронировании применяется выбранный срок или `config.default_deadline_days`.
- Возврат слота в `open` очищает дедлайн.
- В TUI используй `tui/deadline.py::DeadlineEditor` и `deadline_kwargs`; не создавай отдельные поля даты в формах.
- Схема БД: `SCHEMA_VERSION` и `MIGRATION_V2` в `db.py`. При изменении схемы добавляй новую миграцию, не меняй старую. Перед миграцией должен создаваться backup.

## Контакты

- `validation.validate_contact` генерирует Telegram-ссылку `https://t.me/<username>` и Discord-ссылку `https://discord.com/users/<numeric-id>`.
- Discord username без числового ID не имеет универсальной ссылки: его нужно копировать.
- Для отображения/открытия используй `tui/helpers.py::resolve_contact_url` и `activate_contact`; не дублируй логику ссылок.
- В TUI строки таблиц содержат кликабельные пилюли TG/DS. Они создаются через `formatting.contact_pill` и показываются только при наличии контакта.
- `ClickableDataTable` в `tui/widgets.py` обрабатывает клики по ячейкам и передаёт `column_index`. Не заменяй его обычным `DataTable` в таблицах, где нужны контактные действия.
- Клик по пилюле не должен открывать карточку заказа. Для этого `ClickableDataTable` вызывает `event.prevent_default()` и не полагается на `RowSelected` для мыши.
- Клавиатурный Enter по-прежнему открывает карточку через `RowSelected`.

## TUI

- Textual версии 8+.
- Основные экраны: `tui/app.py` (`MainScreen`), `tui/panes.py` (вкладки), `tui/forms.py` (модальные формы), `tui/details.py` (карточки), `tui/deadline.py` (редактор срока).
- Стили — в `CommTrackApp.CSS` в `tui/app.py`.
- Модальные формы наследуются от `FormScreen`; ошибки показывай через `show_error`, не роняй приложение.
- ID виджетов должны быть уникальны в пределах экрана. В разных модалках одинаковые ID допустимы.
- Для тестов TUI используй `app.run_test(size=(120, 40))` и `pilot.pause()`. Проверяй также 80×24, если меняется компоновка.
- Быстрое создание заказчика: `NewClientScreen` + `ClientPicker` в `tui/forms.py`. В YCH-слоте создание заказчика должно автоматически переводить слот в `reserved` и показывать дедлайн.
- Таблицы коммишек, слотов и заказчиков содержат контакты; при изменении набора колонок обновляй и `add_row`, и обработчики кликов.

## CLI

- CLI на Typer; `B008` для `cli.py` отключён в `pyproject.toml`.
- Для ошибок используй `handle_errors`; не показывай traceback пользователю.
- `--days` и `--due` взаимоисключающие.
- `commtrack ych new` не принимает дедлайн проекта: создаваемые слоты свободны.
- `commtrack due ID -` очищает дедлайн.
- CLI — вспомогательный интерфейс. Основной функционал должен быть доступен в TUI.

## Тесты

- `tests/test_services.py` — бизнес-логика.
- `tests/test_cli.py` — CLI через `CliRunner`.
- `tests/test_tui.py` — Textual через `run_test`; временная БД.
- `tests/test_validation.py` — деньги, даты, контакты, сроки.
- `tests/test_migration.py` — миграции и backup.
- `tests/test_config.py` — конфиг.
- Тесты не должны обращаться к сети и к домашней базе.
- При изменении поведения обновляй `README.md` (English), `README.rus.md` (Russian) и TUI-справку.

## Лицензия

- Проект распространяется по FURLS 1.0 (`LicenseRef-FURLS-1.0`), а не по MIT.
- FURLS — source-available, не OSI/FSF и несовместима с GPL/AGPL.
- Не перелицензируй сторонние зависимости под FURLS; они остаются под своими лицензиями.
- Сохраняй `LICENSE.md`, `NOTICE.md` (Deed Roll) и `THIRD_PARTY_NOTICES.md`.
- При добавлении GPL/AGPL-зависимости сначала обсуди с пользователем смену лицензии.

## Git

- Не коммить и не пушь без явной просьбы пользователя.
- Не коммить `.venv`, кэши, `*.egg-info`, временные БД.
- Глобальные `user.name` и `user.email` настроены:
  `NAtaliyaMIrPay <NAtaliyaMIrPay@users.noreply.github.com>`.
- Commit messages — краткие, на английском, в повелительном наклонении.
