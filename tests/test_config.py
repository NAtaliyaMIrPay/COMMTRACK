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
