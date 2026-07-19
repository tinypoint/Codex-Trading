from __future__ import annotations

from pathlib import Path

import pytest

from codex_trading.server.settings import ServerSettings


def test_environment_settings_pin_codex_home_to_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CODEX_TRADING_ROOT", str(tmp_path))
    frontend_dist = tmp_path / "built-ui"
    monkeypatch.setenv("CODEX_TRADING_FRONTEND_DIST", str(frontend_dist))
    settings = ServerSettings.from_environment()
    assert settings.repository_root == tmp_path
    assert settings.codex_home == tmp_path / ".codex"
    assert settings.frontend_dist == frontend_dist
    assert settings.codex_command == ("codex", "app-server", "--stdio", "--strict-config")


def test_packaged_web_ui_is_fallback_outside_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CODEX_TRADING_ROOT", str(tmp_path))
    monkeypatch.delenv("CODEX_TRADING_FRONTEND_DIST", raising=False)
    settings = ServerSettings.from_environment()
    assert settings.frontend_dist.name == "webui"
