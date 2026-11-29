from __future__ import annotations

import asyncio

from textual.coordinate import Coordinate
from textual.widgets import Button, Checkbox, DataTable, Input, Select

from commtrack.config import Config
from commtrack.db import Database
from commtrack.tui.app import CommTrackApp
from commtrack.tui.deadline import DeadlineEditor
from commtrack.tui.details import ClientDetailScreen, OrderDetailScreen
from commtrack.tui.forms import SettingsFormScreen
from commtrack.tui.widgets import TableRowClicked


def test_tui_commission_payment_and_detail(tmp_path):
    async def scenario():
        app = CommTrackApp(Database(tmp_path / "tui.db"), Config())
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await pilot.press("a")
            await pilot.pause()
            assert type(app.screen).__name__ == "CommissionFormScreen"
            app.screen.query_one("#title", Input).value = "TUI portrait"
            app.screen.query_one("#price", Input).value = "1500"
            app.screen.query_one("#currency", Input).value = "RUB"
            editor = app.screen.query_one("#deadline-editor", DeadlineEditor)
            editor.query_one("#deadline-preset", Select).value = "custom"
            editor.query_one("#deadline-days", Input).value = "5"
            await pilot.pause()
            await pilot.click("#save")
            await pilot.pause()
            assert type(app.screen).__name__ == "MainScreen"
            orders = app.service.list_orders()
            assert len(orders) == 1
            assert orders[0].deadline_days == 5
            assert app.screen.query_one("#dash-table", DataTable).row_count == 1

            table = app.screen.query_one("#dash-table", DataTable)
            await pilot.click(offset=(table.region.x + 4, table.region.y + 2))
            await pilot.pause()
            assert type(app.screen).__name__ == "OrderDetailScreen"
            await pilot.click("#pay")
            await pilot.pause()
            app.screen.query_one("#amount", Input).value = "500"
            await pilot.click("#save")
            await pilot.pause()
            assert type(app.screen).__name__ == "OrderDetailScreen"
            assert app.service.get_order(orders[0].id).paid_minor == 50000
            assert app.screen.query_one("#payments", DataTable).row_count == 1

            await pilot.press("escape")
            await pilot.pause()
            assert type(app.screen).__name__ == "MainScreen"

    asyncio.run(scenario())


def test_tui_client_contact_and_detail(tmp_path):
    async def scenario():
        app = CommTrackApp(Database(tmp_path / "tui.db"), Config())
        client = app.service.add_client("Alice")
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            tabs = app.screen.query_one("TabbedContent")
            tabs.active = "tab-clients"
            await pilot.pause()
            assert app.screen.query_one("#client-table", DataTable).row_count == 1
            await pilot.click("#client-contact-add")
            await pilot.pause()
            assert type(app.screen).__name__ == "ContactFormScreen"
            app.screen.query_one("#handle", Input).value = "alice"
            await pilot.click("#save")
            await pilot.pause()
            assert len(app.service.get_client(client.id).contacts) == 1
            assert app.screen.query_one("#contact-table", DataTable).row_count == 1

            app.push_screen(ClientDetailScreen(app.service, client.id))
            await pilot.pause()
            assert type(app.screen).__name__ == "ClientDetailScreen"
            assert app.screen.query_one("#contacts", DataTable).row_count == 1
            await pilot.press("escape")
            await pilot.pause()
            assert type(app.screen).__name__ == "MainScreen"

    asyncio.run(scenario())


def test_tui_ych_project_and_slot(tmp_path):
    async def scenario():
        app = CommTrackApp(Database(tmp_path / "tui.db"), Config())
        client = app.service.add_client("Alice")
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            tabs = app.screen.query_one("TabbedContent")
            tabs.active = "tab-ych"
            await pilot.pause()
            await pilot.press("a")
            await pilot.pause()
            assert type(app.screen).__name__ == "YchProjectFormScreen"
            app.screen.query_one("#title", Input).value = "YCH Autumn"
            app.screen.query_one("#price", Input).value = "3000"
            app.screen.query_one("#slots", Input).value = "2"
            await pilot.click("#save")
            await pilot.pause()
            assert type(app.screen).__name__ == "MainScreen"
            projects = app.service.list_ych_projects()
            assert len(projects) == 1
            slots = app.service.list_ych_slots(projects[0].id)
            assert len(slots) == 2
            assert all(slot.deadline_date is None for slot in slots)
            assert app.screen.query_one("#project-table", DataTable).row_count == 1
            assert app.screen.query_one("#slot-table", DataTable).row_count == 2

            await pilot.click("#ych-add-slot")
            await pilot.pause()
            assert type(app.screen).__name__ == "YchSlotFormScreen"
            app.screen.query_one("#client", Select).value = client.id
            await pilot.pause()
            app.screen.query_one("#status", Select).value = "reserved"
            editor = app.screen.query_one("#slot-deadline-editor", DeadlineEditor)
            assert editor.display is True
            editor.query_one("#deadline-preset", Select).value = "custom"
            editor.query_one("#deadline-days", Input).value = "3"
            await pilot.pause()
            app.screen.query_one("#price", Input).value = "3500"
            await pilot.click("#save")
            await pilot.pause()
            assert type(app.screen).__name__ == "MainScreen"
            slots = app.service.list_ych_slots(projects[0].id)
            assert len(slots) == 3
            reserved = next(slot for slot in slots if slot.status == "reserved")
            assert reserved.deadline_days == 3

    asyncio.run(scenario())


def test_tui_export_and_help(tmp_path):
    async def scenario():
        app = CommTrackApp(Database(tmp_path / "tui.db"), Config())
        app.service.add_client("Alice")
        app.service.add_commission("Portrait", client_id=1, price_minor=100000)
        output = tmp_path / "export.json"
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            tabs = app.screen.query_one("TabbedContent")
            tabs.active = "tab-earnings"
            await pilot.pause()
            await pilot.click("#earn-export")
            await pilot.pause()
            assert type(app.screen).__name__ == "ExportFormScreen"
            app.screen.query_one("#output", Input).value = str(output)
            await pilot.click("#save")
            await pilot.pause()
            assert type(app.screen).__name__ == "MainScreen"
            assert output.exists()

            await pilot.press("?")
            await pilot.pause()
            assert type(app.screen).__name__ == "HelpScreen"
            await pilot.press("escape")
            await pilot.pause()
            assert type(app.screen).__name__ == "MainScreen"

    asyncio.run(scenario())


def test_tui_archive_toggles(tmp_path):
    async def scenario():
        app = CommTrackApp(Database(tmp_path / "tui.db"), Config())
        client = app.service.add_client("Archived client")
        order = app.service.add_commission("Archived order", client_id=client.id)
        project = app.service.add_ych_project("Archived YCH", slots_total=1, auto_create_slots=True)
        app.service.update_client(client.id, archived=True)
        app.service.archive_order(order.id)
        app.service.archive_ych_project(project.id)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            tabs = app.screen.query_one("TabbedContent")

            tabs.active = "tab-commissions"
            await pilot.pause()
            pane = app.screen.query_one("CommissionsPane")
            assert pane.query_one("#commission-table", DataTable).row_count == 0
            pane.query_one("#comm-archive", Checkbox).value = True
            await pilot.pause()
            assert pane.query_one("#commission-table", DataTable).row_count == 1

            tabs.active = "tab-clients"
            await pilot.pause()
            pane = app.screen.query_one("ClientsPane")
            assert pane.query_one("#client-table", DataTable).row_count == 0
            pane.query_one("#client-archive", Checkbox).value = True
            await pilot.pause()
            assert pane.query_one("#client-table", DataTable).row_count == 1

            tabs.active = "tab-ych"
            await pilot.pause()
            pane = app.screen.query_one("YchPane")
            assert pane.query_one("#project-table", DataTable).row_count == 0
            pane.query_one("#ych-archive", Checkbox).value = True
            await pilot.pause()
            assert pane.query_one("#project-table", DataTable).row_count == 1
            assert pane.query_one("#slot-table", DataTable).row_count == 1

    asyncio.run(scenario())


def test_tui_settings_writes_custom_config(tmp_path):
    async def scenario():
        config_path = tmp_path / "config.toml"
        config = Config()
        config.save(config_path)
        app = CommTrackApp(Database(tmp_path / "tui.db"), config, config_path=config_path)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app.push_screen(SettingsFormScreen())
            await pilot.pause()
            app.screen.query_one("#due_days", Input).value = "7"
            app.screen.query_one("#default_deadline_days", Input).value = "10"
            app.screen.query_one("#language", Select).value = "ru"
            await pilot.click("#save")
            await pilot.pause()
            assert app.config.due_soon_days == 7
            assert app.config.default_deadline_days == 10
            assert app.config.language == "ru"
            text = config_path.read_text(encoding="utf-8")
            assert "due_soon_days = 7" in text
            assert "default_deadline_days = 10" in text
            assert 'language = "ru"' in text

    asyncio.run(scenario())


def test_tui_open_slot_has_no_deadline_until_booking(tmp_path):
    async def scenario():
        app = CommTrackApp(Database(tmp_path / "tui.db"), Config())
        client = app.service.add_client("Alice")
        project = app.service.add_ych_project("YCH", slots_total=1, auto_create_slots=True)
        slot = app.service.list_ych_slots(project.id)[0]
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app.push_screen(OrderDetailScreen(app.service, slot.id))
            await pilot.pause()
            from textual.widgets import Button

            assert app.screen.query_one("#deadline", Button).disabled is True
            await pilot.click("#edit")
            await pilot.pause()
            editor = app.screen.query_one("#slot-deadline-editor", DeadlineEditor)
            assert editor.display is False
            app.screen.query_one("#client", Select).value = client.id
            await pilot.pause()
            assert app.screen.query_one("#status", Select).value == "reserved"
            assert editor.display is True
            await pilot.click("#save")
            await pilot.pause()
            booked = app.service.get_order(slot.id)
            assert booked.status == "reserved"
            assert booked.deadline_days == 14
            assert booked.deadline_date is not None

    asyncio.run(scenario())


def test_tui_quick_create_client_from_commission(tmp_path):
    async def scenario():
        app = CommTrackApp(Database(tmp_path / "tui.db"), Config())
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await pilot.press("a")
            await pilot.pause()
            app.screen.query_one("#title", Input).value = "Quick client order"
            await pilot.click("#new-client")
            await pilot.pause()
            assert type(app.screen).__name__ == "NewClientScreen"
            app.screen.query_one("#name", Input).value = "Bob"
            app.screen.query_one("#telegram", Input).value = "bob_tg"
            app.screen.query_one("#discord", Input).value = "123456789"
            await pilot.click("#save")
            await pilot.pause()
            assert type(app.screen).__name__ == "CommissionFormScreen"
            clients = app.service.list_clients()
            assert len(clients) == 1
            assert clients[0].name == "Bob"
            assert [contact.platform for contact in clients[0].contacts] == [
                "telegram",
                "discord",
            ]
            assert app.screen.query_one("#client", Select).value == clients[0].id
            await pilot.click("#save")
            await pilot.pause()
            order = app.service.list_orders()[0]
            assert order.client_id == clients[0].id
            assert order.title == "Quick client order"

    asyncio.run(scenario())


def test_tui_quick_create_client_from_slot_books_slot(tmp_path):
    async def scenario():
        app = CommTrackApp(Database(tmp_path / "tui.db"), Config())
        project = app.service.add_ych_project("YCH", slots_total=1, auto_create_slots=True)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            tabs = app.screen.query_one("TabbedContent")
            tabs.active = "tab-ych"
            await pilot.pause()
            await pilot.click("#ych-add-slot")
            await pilot.pause()
            await pilot.click("#new-client")
            await pilot.pause()
            app.screen.query_one("#name", Input).value = "Carol"
            app.screen.query_one("#telegram", Input).value = "carol_tg"
            await pilot.click("#save")
            await pilot.pause()
            assert type(app.screen).__name__ == "YchSlotFormScreen"
            assert app.screen.query_one("#status", Select).value == "reserved"
            editor = app.screen.query_one("#slot-deadline-editor", DeadlineEditor)
            assert editor.display is True
            await pilot.click("#save")
            await pilot.pause()
            slot = next(
                slot for slot in app.service.list_ych_slots(project.id) if slot.status == "reserved"
            )
            assert slot.client_id is not None
            assert slot.deadline_days == 14
            assert slot.deadline_date is not None

    asyncio.run(scenario())


def test_tui_quick_create_client_cancel_and_validation(tmp_path):
    async def scenario():
        app = CommTrackApp(Database(tmp_path / "tui.db"), Config())
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await pilot.press("a")
            await pilot.pause()
            app.screen.query_one("#title", Input).value = "Keep me"
            await pilot.click("#new-client")
            await pilot.pause()
            await pilot.click("#save")
            await pilot.pause()
            assert type(app.screen).__name__ == "NewClientScreen"
            assert app.service.list_clients() == []
            await pilot.click("#cancel")
            await pilot.pause()
            assert type(app.screen).__name__ == "CommissionFormScreen"
            assert app.screen.query_one("#title", Input).value == "Keep me"
            assert app.service.list_clients() == []

    asyncio.run(scenario())


def test_tui_quick_create_client_keeps_slot_deadline(tmp_path):
    async def scenario():
        app = CommTrackApp(Database(tmp_path / "tui.db"), Config())
        first = app.service.add_client("Alice")
        project = app.service.add_ych_project("YCH", slots_total=1, auto_create_slots=True)
        slot = app.service.list_ych_slots(project.id)[0]
        slot = app.service.update_order(
            slot.id,
            client_id=first.id,
            status="reserved",
            deadline_days=3,
        )
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app.push_screen(OrderDetailScreen(app.service, slot.id))
            await pilot.pause()
            await pilot.click("#edit")
            await pilot.pause()
            await pilot.click("#new-client")
            await pilot.pause()
            app.screen.query_one("#name", Input).value = "Bob"
            await pilot.click("#save")
            await pilot.pause()
            assert type(app.screen).__name__ == "YchSlotFormScreen"
            assert app.screen.query_one("#status", Select).value == "reserved"
            editor = app.screen.query_one("#slot-deadline-editor", DeadlineEditor)
            assert editor.query_one("#deadline-preset", Select).value == "3"
            selected = app.screen.query_one("#client", Select).value
            assert selected != first.id
            await pilot.click("#save")
            await pilot.pause()
            updated = app.service.get_order(slot.id)
            assert updated.client_id == selected
            assert updated.deadline_days == 3

    asyncio.run(scenario())


def test_tui_quick_create_previews_contact_links(tmp_path):
    async def scenario():
        app = CommTrackApp(Database(tmp_path / "tui.db"), Config())
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await pilot.press("a")
            await pilot.pause()
            await pilot.click("#new-client")
            await pilot.pause()
            telegram = app.screen.query_one("#telegram", Input)
            discord = app.screen.query_one("#discord", Input)
            telegram.value = "@bob"
            discord.value = "123456789"
            await pilot.pause()
            assert str(app.screen.query_one("#telegram-preview").render()) == "https://t.me/bob"
            assert (
                str(app.screen.query_one("#discord-preview").render())
                == "https://discord.com/users/123456789"
            )
            app.screen.query_one("#name", Input).value = "Bob"
            await pilot.click("#save")
            await pilot.pause()
            client = app.service.list_clients()[0]
            assert client.contact_for("telegram").url == "https://t.me/bob"
            assert client.contact_for("discord").url == "https://discord.com/users/123456789"

    asyncio.run(scenario())


def test_tui_contact_pills_in_rows_and_actions(tmp_path):
    async def scenario():
        app = CommTrackApp(Database(tmp_path / "tui.db"), Config())
        with_contacts = app.service.add_client(
            "Alice",
            contacts=[
                {"platform": "telegram", "handle": "alice"},
                {"platform": "discord", "handle": "alice_ds"},
            ],
        )
        without_contacts = app.service.add_client("Bob")
        order = app.service.add_commission(
            "Portrait",
            client_id=with_contacts.id,
            price_minor=100000,
            deadline_days=7,
        )
        app.service.add_commission(
            "No contacts",
            client_id=without_contacts.id,
            deadline_days=7,
        )
        project = app.service.add_ych_project("YCH", slots_total=1, auto_create_slots=True)
        slot = app.service.list_ych_slots(project.id)[0]
        app.service.update_order(slot.id, client_id=with_contacts.id, status="reserved")
        opened = []
        copied = []
        app.open_url = lambda url: opened.append(url)
        app.copy_to_clipboard = lambda text: copied.append(text)

        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            tabs = app.screen.query_one("TabbedContent")
            tabs.active = "tab-commissions"
            await pilot.pause()
            from commtrack.tui.panes import CommissionsPane

            pane = app.screen.query_one(CommissionsPane)
            table = app.screen.query_one("#commission-table", DataTable)
            row_index = next(index for index, item in enumerate(pane.orders) if item.id == order.id)
            cells = table.get_row_at(row_index)
            assert str(cells[pane.comm_tg_column]).strip() == "TG"
            assert str(cells[pane.comm_ds_column]).strip() == "DS"
            pane.on_table_row_clicked(TableRowClicked(table, row_index, None, pane.comm_tg_column))
            pane.on_table_row_clicked(TableRowClicked(table, row_index, None, pane.comm_ds_column))
            await pilot.pause()
            assert opened == ["https://t.me/alice"]
            assert copied == ["alice_ds"]
            assert type(app.screen).__name__ == "MainScreen"

            tabs.active = "tab-clients"
            await pilot.pause()
            from commtrack.tui.panes import ClientsPane

            clients_pane = app.screen.query_one(ClientsPane)
            client_table = app.screen.query_one("#client-table", DataTable)
            bob_index = next(
                index
                for index, item in enumerate(clients_pane.clients)
                if item.id == without_contacts.id
            )
            bob_cells = client_table.get_row_at(bob_index)
            assert str(bob_cells[clients_pane.client_tg_column]) == ""
            assert str(bob_cells[clients_pane.client_ds_column]) == ""

            tabs.active = "tab-ych"
            await pilot.pause()
            from commtrack.tui.panes import YchPane

            ych_pane = app.screen.query_one(YchPane)
            slot_table = app.screen.query_one("#slot-table", DataTable)
            slot_index = next(
                index for index, item in enumerate(ych_pane.slots) if item.id == slot.id
            )
            slot_cells = slot_table.get_row_at(slot_index)
            assert str(slot_cells[ych_pane.slot_tg_column]).strip() == "TG"
            assert str(slot_cells[ych_pane.slot_ds_column]).strip() == "DS"

    asyncio.run(scenario())


def test_tui_contact_pill_click_does_not_open_order(tmp_path):
    async def scenario():
        app = CommTrackApp(Database(tmp_path / "tui.db"), Config())
        client = app.service.add_client(
            "Alice", contacts=[{"platform": "telegram", "handle": "alice"}]
        )
        app.service.add_commission(
            "Portrait", client_id=client.id, price_minor=100000, deadline_days=7
        )
        opened = []
        app.open_url = lambda url: opened.append(url)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            tabs = app.screen.query_one("TabbedContent")
            tabs.active = "tab-commissions"
            await pilot.pause()
            from commtrack.tui.panes import CommissionsPane

            pane = app.screen.query_one(CommissionsPane)
            table = app.screen.query_one("#commission-table", DataTable)
            cell = table._get_cell_region(Coordinate(0, pane.comm_tg_column))
            await pilot.click(
                offset=(
                    table.region.x + cell.x + cell.width // 2,
                    table.region.y + cell.y + 1,
                )
            )
            await pilot.pause()
            assert opened == ["https://t.me/alice"]
            assert type(app.screen).__name__ == "MainScreen"

    asyncio.run(scenario())


def test_resolve_contact_url_fallback():
    from commtrack.models import Contact
    from commtrack.tui.helpers import resolve_contact_url

    telegram = Contact(
        id=1,
        client_id=1,
        platform="telegram",
        handle="alice",
        url=None,
    )
    discord_id = Contact(
        id=2,
        client_id=1,
        platform="discord",
        handle="123456789",
        url=None,
    )
    discord_name = Contact(
        id=3,
        client_id=1,
        platform="discord",
        handle="alice_ds",
        url=None,
    )
    assert resolve_contact_url(telegram) == "https://t.me/alice"
    assert resolve_contact_url(discord_id) == "https://discord.com/users/123456789"
    assert resolve_contact_url(discord_name) is None


def test_tui_english_and_russian_labels(tmp_path):
    async def scenario():
        app = CommTrackApp(Database(tmp_path / "en.db"), Config(language="en"))
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            tabs = app.screen.query_one("TabbedContent")
            tabs.active = "tab-commissions"
            await pilot.pause()
            await pilot.press("a")
            await pilot.pause()
            assert app.screen.query_one("#save", Button).label == "Save"
            await pilot.press("escape")
            await pilot.pause()

        app = CommTrackApp(Database(tmp_path / "ru.db"), Config(language="ru"))
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            tabs = app.screen.query_one("TabbedContent")
            tabs.active = "tab-commissions"
            await pilot.pause()
            await pilot.press("a")
            await pilot.pause()
            assert app.screen.query_one("#save", Button).label == "Сохранить"

    asyncio.run(scenario())
