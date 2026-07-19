from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from codex_trading.server.api import trading as trading_api
from codex_trading.server.app import create_app
from codex_trading.server.settings import ServerSettings


def _client(tmp_path) -> TestClient:
    home = tmp_path / ".codex"
    home.mkdir()
    settings = ServerSettings(
        repository_root=tmp_path,
        codex_home=home,
        frontend_dist=tmp_path / "frontend" / "dist",
    )
    return TestClient(
        create_app(settings=settings, codex=SimpleNamespace()),
        client=("127.0.0.1", 50000),
    )


def test_profiles_are_readonly_and_no_broker_write_route_exists(tmp_path) -> None:
    with _client(tmp_path) as client:
        payload = client.get("/trading/profiles").json()
        assert payload["status"] == "ok"
        assert payload["profiles"]
        assert all(profile["readonly"] is True for profile in payload["profiles"])
        assert all("config" not in profile for profile in payload["profiles"])
        paths = {
            route.path
            for route in client.app.routes
            if getattr(route, "path", "").startswith("/trading")
        }
        assert not any(
            word in path
            for path in paths
            for word in ("place", "cancel", "modify", "halt", "runner")
        )


def test_readonly_operations_are_structured_and_redacted(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        trading_api,
        "check_connection",
        lambda profile_id: {
            "status": "error",
            "profile_id": profile_id,
            "error": "missing api_key=super-secret-1234567890",
            "api_key": "super-secret-1234567890",
            "readonly": True,
        },
    )
    monkeypatch.setattr(
        trading_api,
        "get_positions",
        lambda profile_id: {"status": "ok", "profile_id": profile_id, "positions": []},
    )
    with _client(tmp_path) as client:
        checked = client.get("/trading/check?profile_id=ibkr-paper-local").json()
        assert checked["api_key"] == "[REDACTED]"
        assert "super-secret" not in checked["error"]
        positions = client.get("/trading/positions?profile_id=ibkr-paper-local").json()
        assert positions == {
            "status": "ok",
            "profile_id": "ibkr-paper-local",
            "positions": [],
        }


def test_readonly_inputs_are_bounded(tmp_path) -> None:
    with _client(tmp_path) as client:
        assert client.get("/trading/check?profile_id=../secret").status_code == 400
        assert (
            client.get("/trading/quote?profile_id=ibkr-paper-local&symbol=%3Bdrop").status_code
            == 400
        )
        assert (
            client.get(
                "/trading/history?profile_id=ibkr-paper-local&symbol=AAPL.US&limit=1001"
            ).status_code
            == 422
        )


@pytest.mark.parametrize(
    "key",
    [
        "apiKey",
        "token",
        "api_secret",
        "access_token",
        "refreshToken",
        "client-secret",
        "privateKeyPem",
        "passphrase",
        "authorizationHeader",
        "cookie",
        "sessionId",
        "brokerCredential",
        "PASSWORD",
    ],
)
def test_structured_secret_keys_are_normalized_and_redacted(key: str) -> None:
    payload = {
        "status": "ok",
        "account_id": "account-1",
        "position": {"symbol": "AAPL.US", "quantity": 3},
        "nested": [{key: "x"}, {"safe": "visible"}],
    }
    safe = trading_api._safe(payload)
    assert safe["nested"] == [{key: "[REDACTED]"}, {"safe": "visible"}]
    assert safe["account_id"] == "account-1"
    assert safe["position"] == {"symbol": "AAPL.US", "quantity": 3}
