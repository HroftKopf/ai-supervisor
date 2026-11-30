from __future__ import annotations

from pathlib import Path


def test_settings_fixture_does_not_read_user_config(settings) -> None:
    assert settings.orchestration.mode == "strategy-driven"
    assert settings.config_path != Path("config.toml").resolve()
    assert str(settings.config_path).startswith("/tmp/") or "pytest" in str(settings.config_path)
    assert settings.env_path != Path(".env").resolve()
    assert settings.secrets.kimi_api_key.get_secret_value() == "synthetic-kimi"
    assert settings.secrets.deepseek_api_key.get_secret_value() == "synthetic-deepseek"
