from __future__ import annotations

from commtrack.config import Config


def test_default_deadline_days_roundtrip(tmp_path):
    path = tmp_path / "config.toml"
    Config(default_deadline_days=10).save(path)
    loaded = Config.load(path)
    assert loaded.default_deadline_days == 10
    assert "default_deadline_days = 10" in path.read_text(encoding="utf-8")


def test_default_deadline_days_fallback(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("[general]\n", encoding="utf-8")
    assert Config.load(path).default_deadline_days == 14


def test_language_roundtrip(tmp_path):
    path = tmp_path / "config.toml"
    Config(language="ru").save(path)
    loaded = Config.load(path)
    assert loaded.language == "ru"
    assert 'language = "ru"' in path.read_text(encoding="utf-8")


def test_invalid_language_falls_back_to_auto(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('[general]\nlanguage = "de"\n', encoding="utf-8")
    assert Config.load(path).language == "auto"
