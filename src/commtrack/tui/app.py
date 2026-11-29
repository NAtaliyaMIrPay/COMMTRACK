from __future__ import annotations

from pathlib import Path

from textual.app import App, ComposeResult
from textual.screen import Screen
from textual.widgets import Footer, Header, TabbedContent, TabPane

from commtrack.config import Config, default_config_path
from commtrack.db import Database
from commtrack.services import CommTrack
from commtrack.tui.forms import (
    ExportFormScreen,
    HelpScreen,
    SettingsFormScreen,
)
from commtrack.tui.panes import (
    ClientsPane,
    CommissionsPane,
    DashboardPane,
    EarningsPane,
    YchPane,
)


class MainScreen(Screen):
    BINDINGS = [
        ("a", "add", "Добавить"),
        ("r", "refresh", "Обновить"),
        ("?", "help", "Помощь"),
        ("ctrl+s", "settings", "Настройки"),
        ("ctrl+e", "export", "Экспорт"),
        ("q", "quit", "Выход"),
    ]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with TabbedContent(initial="tab-dashboard", id="tabs"):
            with TabPane("Дашборд", id="tab-dashboard"):
                yield DashboardPane(classes="pane")
            with TabPane("Коммишки", id="tab-commissions"):
                yield CommissionsPane(classes="pane")
            with TabPane("YCH", id="tab-ych"):
                yield YchPane(classes="pane")
            with TabPane("Заказчики", id="tab-clients"):
                yield ClientsPane(classes="pane")
            with TabPane("Заработок", id="tab-earnings"):
                yield EarningsPane(classes="pane")
        yield Footer()

    def on_mount(self) -> None:
        self.call_after_refresh(self.refresh_all)
        app: CommTrackApp = self.app  # type: ignore[assignment]
        if app.config.notifications:
            dashboard = app.service.dashboard()
            if dashboard.overdue:
                app.notify(
                    f"Просрочено заказов: {len(dashboard.overdue)}. Нажмите r для обновления.",
                    title="COMMTRACK",
                    severity="error",
                    timeout=8,
                )
            elif dashboard.today:
                app.notify(
                    f"Дедлайн сегодня: {len(dashboard.today)}.",
                    title="COMMTRACK",
                    severity="warning",
                    timeout=8,
                )
            elif dashboard.soon:
                app.notify(
                    f"Ближайшие {dashboard.due_soon_days} дн.: {len(dashboard.soon)}.",
                    title="COMMTRACK",
                    timeout=6,
                )

    def _active_pane(self):
        tabs = self.query_one(TabbedContent)
        active = tabs.active
        mapping = {
            "tab-dashboard": DashboardPane,
            "tab-commissions": CommissionsPane,
            "tab-ych": YchPane,
            "tab-clients": ClientsPane,
            "tab-earnings": EarningsPane,
        }
        pane_type = mapping.get(active)
        return self.query_one(pane_type) if pane_type else None

    def refresh_all(self) -> None:
        for pane in self.query(".pane"):
            if hasattr(pane, "refresh_data"):
                pane.refresh_data()

    def action_add(self) -> None:
        pane = self._active_pane()
        if pane is not None and hasattr(pane, "action_add"):
            pane.action_add()

    def action_refresh(self) -> None:
        self.refresh_all()
        self.app.notify("Данные обновлены.")

    def action_help(self) -> None:
        self.app.push_screen(HelpScreen())

    def action_settings(self) -> None:
        self.app.push_screen(SettingsFormScreen(), self._after_form)

    def action_export(self) -> None:
        self.app.push_screen(ExportFormScreen(), self._after_form)

    def action_quit(self) -> None:
        self.app.exit()

    def _after_form(self, result: bool | None) -> None:
        if result:
            self.refresh_all()
            self.app.notify("Готово.")


class CommTrackApp(App):
    CSS = """
    Screen {
        background: $surface;
    }

    #tabs {
        height: 1fr;
    }

    TabbedContent {
        height: 1fr;
    }

    TabPane {
        padding: 0 1;
    }

    .pane {
        height: 1fr;
    }

    .toolbar {
        height: auto;
        padding: 0;
        align: left middle;
    }

    .toolbar Input {
        width: 24;
        margin-right: 1;
    }

    .toolbar Select {
        width: 20;
        margin-right: 1;
    }

    #earn-month {
        width: 12;
    }

    #earn-kind {
        width: 16;
    }

    #earn-currency {
        width: 10;
    }

    .toolbar Button {
        min-width: 0;
        margin-right: 1;
    }

    .toolbar.secondary {
        padding: 0 0 1 0;
    }

    .summary {
        padding: 0 2;
        margin: 0 0 1 0;
        background: $panel;
        border: round $primary;
    }

    .money-line {
        padding: 0 2;
        margin-bottom: 1;
        background: $boost;
        border-left: thick $success;
    }

    .section-title {
        padding: 0;
        text-style: bold;
        color: $accent;
    }

    DataTable {
        height: 1fr;
        min-height: 4;
        border: round $panel;
    }

    ModalScreen {
        align: center middle;
        background: $background 60%;
    }

    .modal-container {
        width: 94%;
        max-width: 120;
        height: 92%;
        background: $surface;
        border: thick $primary;
        padding: 1 2;
    }

    .modal-container.small {
        width: 64;
        height: auto;
        max-height: 24;
    }

    .modal-title {
        text-style: bold;
        color: $accent;
        padding-bottom: 1;
    }

    .form-grid {
        grid-size: 2;
        grid-columns: 18 1fr;
        grid-gutter: 1 2;
        height: auto;
    }

    .form-grid Label {
        padding-top: 1;
    }

    .form-grid TextArea {
        height: 5;
    }

    .client-picker {
        height: auto;
        align: left middle;
    }

    .client-picker Select {
        width: 1fr;
        margin-right: 1;
    }

    .client-picker Button {
        min-width: 0;
    }

    .deadline-editor {
        height: auto;
    }

    #slot-deadline-wrap {
        height: auto;
    }

    .deadline-row {
        height: auto;
        padding-top: 1;
    }

    #deadline-mode {
        width: 100%;
    }

    #deadline-preset {
        width: 18;
        margin-right: 1;
    }

    #deadline-days {
        width: 8;
        margin-right: 1;
    }

    #deadline-relative-time,
    #deadline-absolute-time {
        width: 10;
    }

    #deadline-date {
        width: 14;
        margin-right: 1;
    }

    .deadline-preview {
        color: $text-muted;
        padding-top: 1;
    }

    .form-scroll {
        height: 1fr;
    }

    .form-actions {
        height: auto;
        padding-top: 1;
    }

    .form-actions Button {
        margin-right: 1;
    }

    .error {
        color: $error;
        padding-top: 1;
    }

    .hint {
        color: $text-muted;
        padding-top: 1;
    }

    .detail {
        height: 92%;
    }

    .detail-body {
        padding: 1 0;
    }

    .contact-row {
        height: auto;
        padding: 1 0;
    }

    .contact-button {
        margin-right: 1;
    }

    .contact-copy {
        margin-right: 2;
    }

    .help-text {
        padding: 1 0;
    }

    .confirm-text {
        padding: 1 0;
    }
    """

    BINDINGS = [("ctrl+q", "quit", "Выход")]

    def __init__(self, db: Database, config: Config, config_path: Path | None = None) -> None:
        super().__init__()
        self.db = db
        self.config = config
        self.config_path = config_path or default_config_path()
        self.service = CommTrack(db, config)
        self.title = "COMMTRACK"
        self.sub_title = "Коммишки · YCH · Дедлайны · Заработок"

    def on_mount(self) -> None:
        themes = self.available_themes
        if self.config.theme in themes:
            self.theme = self.config.theme
        self.push_screen(MainScreen())

    def refresh_all(self) -> None:
        for screen in getattr(self, "screen_stack", []):
            if isinstance(screen, MainScreen):
                screen.refresh_all()
                break


def run_tui(
    db: Database | None = None,
    config: Config | None = None,
    config_path: Path | None = None,
) -> None:
    database = db or Database()
    configuration = config or Config.load(config_path)
    app = CommTrackApp(database, configuration, config_path)
    app.run()
