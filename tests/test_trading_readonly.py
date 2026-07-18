from __future__ import annotations

from types import SimpleNamespace

import pytest

from codex_trading.trading import profiles, service
from codex_trading.trading.connectors.alpaca import sdk as alpaca
from codex_trading.trading.connectors.binance import sdk as binance
from codex_trading.trading.connectors.dhan import sdk as dhan
from codex_trading.trading.connectors.futu import sdk as futu
from codex_trading.trading.connectors.longbridge import sdk as longbridge
from codex_trading.trading.connectors.okx import sdk as okx
from codex_trading.trading.connectors.shoonya import sdk as shoonya
from codex_trading.trading.connectors.tiger import sdk as tiger
from codex_trading.trading.connectors.trading212 import sdk as trading212
from codex_trading.trading.types import READ_CAPABILITIES


def test_all_public_profiles_are_readonly() -> None:
    registered = profiles.list_profiles()
    assert len(registered) >= 30
    assert all(profile.readonly for profile in registered)
    assert all(set(profile.capabilities) <= set(READ_CAPABILITIES) for profile in registered)
    assert {
        "alpaca",
        "binance",
        "dhan",
        "futu",
        "ibkr",
        "longbridge",
        "okx",
        "robinhood",
        "shoonya",
        "tiger",
        "trading212",
    } <= {profile.connector for profile in registered}


def test_selected_profile_storage_uses_codex_home(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CODEX_TRADING_HOME", str(tmp_path))
    path = profiles.save_selected_profile_id("alpaca-paper-sdk")
    assert path == tmp_path / "trading-connections.json"
    assert profiles.load_selected_profile_id() == "alpaca-paper-sdk"
    assert path.stat().st_mode & 0o777 == 0o600


def test_service_exports_no_broker_write_operation() -> None:
    assert not hasattr(service, "place_order")
    assert not hasattr(service, "cancel_order")


@pytest.mark.parametrize(
    "module",
    [alpaca, binance, dhan, futu, longbridge, okx, shoonya, tiger, trading212],
)
def test_sdk_write_entrypoints_fail_closed(module) -> None:
    with pytest.raises(PermissionError, match="read-only"):
        module.place_order()
    with pytest.raises(PermissionError, match="read-only"):
        module.cancel_order()


def test_service_dispatches_read_to_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[object] = []

    fake = SimpleNamespace(
        build_config=lambda profile, overrides: {"profile": profile, "overrides": overrides},
        get_positions=lambda config: calls.append(config) or {"status": "ok", "positions": []},
    )
    monkeypatch.setattr(service, "_sdk_module", lambda connector: fake)
    result = service.get_positions("alpaca-paper-sdk", api_key="not-returned")
    assert result["status"] == "ok"
    assert result["connector"] == "alpaca"
    assert "not-returned" not in repr(result)
    assert calls


def test_remote_mcp_profile_is_explicitly_external() -> None:
    result = service.check_connection("robinhood-live-mcp")
    assert result["status"] == "external_mcp_required"
    assert result["readonly"] is True
    assert "directly in Codex" in result["error"]


def test_unconfigured_sdk_status_redacts_secrets(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(alpaca, "get_runtime_root", lambda: tmp_path)
    report = alpaca.check_status(
        alpaca.AlpacaConfig(api_key="secret-key", secret_key="secret-value")
    )
    rendered = repr(report)
    assert "secret-value" not in rendered
    assert "secret-key" not in rendered
