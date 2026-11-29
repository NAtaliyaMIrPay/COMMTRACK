from __future__ import annotations

import ast
import re
from pathlib import Path

from commtrack.i18n import RU, normalize_locale, plural_days, set_locale, tr
from commtrack.models import PAYMENT_METHOD_LABELS, PROJECT_STATUS_LABELS, STATUS_LABELS
from commtrack.tui.deadline import preset_options


def test_locale_switching():
    set_locale("ru")
    assert tr("Add") == "Добавить"
    assert tr("Status: {status}\n", status="Done") == "Статус: Done\n"
    assert plural_days(1) == "1 день"
    assert plural_days(3) == "3 дня"
    assert plural_days(5) == "5 дней"

    set_locale("en")
    assert tr("Add") == "Add"
    assert plural_days(1) == "1 day"
    assert plural_days(3) == "3 days"


def test_normalize_locale():
    assert normalize_locale("ru_RU.UTF-8") == "ru"
    assert normalize_locale("en_US.UTF-8") == "en"
    assert normalize_locale("auto") is None
    assert normalize_locale("de_DE.UTF-8") is None
    assert normalize_locale(None) is None


def test_all_ui_keys_have_russian_translations():
    missing: list[tuple[str, int, str]] = []
    for path in Path("src/commtrack").rglob("*.py"):
        if path.name == "i18n.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if not isinstance(node.func, ast.Name) or node.func.id != "tr":
                continue
            if not node.args or not isinstance(node.args[0], ast.Constant):
                continue
            value = node.args[0].value
            if isinstance(value, str) and value not in RU:
                missing.append((str(path), node.lineno, value))
    assert missing == []


def test_translation_placeholders_match():
    mismatches = []
    for source, translated in RU.items():
        source_fields = set(re.findall(r"\{([^}]+)\}", source))
        translated_fields = set(re.findall(r"\{([^}]+)\}", translated))
        if source_fields != translated_fields:
            mismatches.append((source, translated))
    assert mismatches == []


def test_deadline_presets_are_translated():
    set_locale("ru")
    labels = {value: label for label, value in preset_options()}
    assert labels["1"] == "1 день"
    assert labels["3"] == "3 дня"
    assert labels["14"] == "14 дней"
    assert labels["custom"] == "Свой срок"
    set_locale("en")


def test_dynamic_label_catalogs_are_translated():
    for labels in (STATUS_LABELS, PROJECT_STATUS_LABELS, PAYMENT_METHOD_LABELS):
        assert set(labels.values()) <= set(RU)
