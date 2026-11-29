from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from commtrack.cli import app

runner = CliRunner()


def invoke(args, db: Path, config: Path):
    result = runner.invoke(
        app,
        ["--db", str(db), "--config", str(config), *args],
        catch_exceptions=False,
    )
    assert result.exit_code == 0, result.output
    return result


def test_cli_workflow(tmp_path):
    db = tmp_path / "cli.db"
    config = tmp_path / "config.toml"

    result = invoke(["client", "add", "--name", "Alice", "--telegram", "alice"], db, config)
    assert "Alice" in result.output

    result = invoke(
        [
            "add",
            "commission",
            "--title",
            "Portrait",
            "--client",
            "1",
            "--price",
            "5000",
            "--days",
            "7",
            "--param",
            "size=A4",
        ],
        db,
        config,
    )
    assert "Commission #1 created." in result.output

    result = invoke(["pay", "1", "2500", "--method", "card"], db, config)
    assert "Payment" in result.output

    result = invoke(["list", "--json"], db, config)
    data = json.loads(result.output)
    assert data[0]["title"] == "Portrait"
    assert data[0]["paid_minor"] == 250000
    assert data[0]["balance_minor"] == 250000

    result = invoke(["show", "1", "--json"], db, config)
    data = json.loads(result.output)
    assert data["order"]["params"] == {"size": "A4"}
    assert data["order"]["deadline_days"] == 7
    assert data["client"]["contacts"][0]["platform"] == "telegram"

    result = invoke(["today", "--json"], db, config)
    dashboard = json.loads(result.output)
    assert dashboard["active_count"] == 1
    assert dashboard["totals"][0]["currency"] == "RUB"

    result = invoke(["stats", "--json"], db, config)
    report = json.loads(result.output)
    assert report["rows"][0]["kind"] == "commission"
    assert report["rows"][0]["received_minor"] == 250000

    result = invoke(["status", "1", "in_progress"], db, config)
    assert "In progress" in result.output
    result = invoke(["due", "1", "2026-12-05 18:00"], db, config)
    assert "2026-12-05 18:00" in result.output
    result = invoke(["show", "1", "--json"], db, config)
    assert json.loads(result.output)["order"]["deadline_days"] is None
    result = invoke(["due", "1", "--days", "3"], db, config)
    assert "3 days from creation" in result.output
    result = invoke(["show", "1", "--json"], db, config)
    assert json.loads(result.output)["order"]["deadline_days"] == 3
    result = invoke(["edit", "1", "--days", "5"], db, config)
    assert "5 days" in result.output
    result = invoke(["show", "1", "--json"], db, config)
    assert json.loads(result.output)["order"]["deadline_days"] == 5
    result = invoke(["edit", "1", "--title", "Portrait v2"], db, config)
    assert "Portrait v2" in result.output


def test_cli_ych_and_contacts(tmp_path):
    db = tmp_path / "cli.db"
    config = tmp_path / "config.toml"
    invoke(["client", "add", "--name", "Alice"], db, config)
    invoke(
        ["ych", "new", "YCH Autumn", "--price", "3000", "--slots", "2"],
        db,
        config,
    )
    result = invoke(["ych", "show", "1", "--json"], db, config)
    data = json.loads(result.output)
    assert data["project"]["slots_created"] == 2
    assert len(data["slots"]) == 2
    assert all(slot["deadline_date"] is None for slot in data["slots"])

    invoke(
        [
            "ych",
            "add-slot",
            "1",
            "--slot",
            "3",
            "--client",
            "1",
            "--price",
            "3500",
            "--status",
            "reserved",
        ],
        db,
        config,
    )
    result = invoke(["list", "--type", "ych", "--json"], db, config)
    data = json.loads(result.output)
    assert len(data) == 3
    slot = next(order for order in data if order["slot_number"] == 3)
    assert slot["deadline_days"] == 14
    assert slot["deadline_date"] is not None

    invoke(
        ["client", "contact-add", "1", "--platform", "discord", "--handle", "123456789"],
        db,
        config,
    )
    result = invoke(["client", "show", "1", "--json"], db, config)
    data = json.loads(result.output)
    assert len(data["contacts"]) == 1
    assert data["contacts"][0]["url"] == "https://discord.com/users/123456789"

    result = invoke(["ych", "list", "--json"], db, config)
    projects = json.loads(result.output)
    assert projects[0]["title"] == "YCH Autumn"

    invoke(["ych", "archive", "1"], db, config)
    result = invoke(["ych", "list", "--json"], db, config)
    assert json.loads(result.output) == []
    invoke(["ych", "restore", "1"], db, config)
    result = invoke(["ych", "list", "--json"], db, config)
    assert json.loads(result.output)[0]["title"] == "YCH Autumn"


def test_cli_export_backup_and_init(tmp_path):
    db = tmp_path / "cli.db"
    config = tmp_path / "custom.toml"
    invoke(["client", "add", "--name", "Alice"], db, config)
    invoke(
        ["add", "commission", "--title", "Portrait", "--client", "1", "--price", "1000"],
        db,
        config,
    )

    json_path = tmp_path / "export.json"
    invoke(["export", "--format", "json", "--output", str(json_path)], db, config)
    assert json_path.exists()
    assert json.loads(json_path.read_text(encoding="utf-8"))["app"] == "commtrack"

    csv_dir = tmp_path / "csv-export"
    invoke(["export", "--format", "csv", "--output", str(csv_dir)], db, config)
    assert (csv_dir / "orders.csv").exists()
    assert (csv_dir / "payments.csv").exists()

    backup_path = tmp_path / "backup.db"
    invoke(["backup", "--output", str(backup_path)], db, config)
    assert backup_path.exists()

    init_config = tmp_path / "init.toml"
    invoke(
        [
            "init",
            "--currency",
            "USD",
            "--due-days",
            "5",
            "--default-deadline-days",
            "10",
            "--language",
            "ru",
        ],
        db,
        init_config,
    )
    text = init_config.read_text(encoding="utf-8")
    assert 'default_currency = "USD"' in text
    assert "due_soon_days = 5" in text
    assert "default_deadline_days = 10" in text
    assert 'language = "ru"' in text


def test_cli_errors_are_readable(tmp_path):
    db = tmp_path / "cli.db"
    config = tmp_path / "config.toml"
    result = runner.invoke(
        app,
        ["--db", str(db), "--config", str(config), "show", "999"],
    )
    assert result.exit_code == 1
    assert "not found" in result.output


def test_cli_open_slot_rejects_deadline(tmp_path):
    db = tmp_path / "cli.db"
    config = tmp_path / "config.toml"
    invoke(["ych", "new", "YCH", "--slots", "1"], db, config)
    result = runner.invoke(
        app,
        ["--db", str(db), "--config", str(config), "ych", "add-slot", "1", "--days", "3"],
    )
    assert result.exit_code == 1
    assert "open slot cannot have a deadline" in result.output


def test_cli_assigning_client_books_open_slot(tmp_path):
    db = tmp_path / "cli.db"
    config = tmp_path / "config.toml"
    invoke(["client", "add", "--name", "Alice"], db, config)
    invoke(["ych", "new", "YCH", "--slots", "1"], db, config)
    invoke(["edit", "1", "--client", "1"], db, config)
    result = invoke(["show", "1", "--json"], db, config)
    data = json.loads(result.output)["order"]
    assert data["status"] == "reserved"
    assert data["deadline_days"] == 14
    assert data["deadline_date"] is not None


def test_cli_help_is_english():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "local tracker for commissions" in result.output
