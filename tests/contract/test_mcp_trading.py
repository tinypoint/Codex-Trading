from __future__ import annotations

import json

import pytest

from codex_trading.mcp.server import mcp
from codex_trading.mcp.trading import (
    trading_connections_handler,
    trading_select_connection_handler,
)

EXPECTED = {
    "trading_connections",
    "trading_select_connection",
    "trading_check",
    "trading_account",
    "trading_positions",
    "trading_orders",
    "trading_quote",
    "trading_history",
}


@pytest.mark.anyio
async def test_mcp_exposes_only_read_connector_operations() -> None:
    tools = await mcp.get_tools()
    names = set(tools)
    assert names >= EXPECTED
    assert not any(
        term in name
        for name in names
        for term in ("place_order", "submit_order", "cancel_order", "modify_order")
    )
    assert set(tools["trading_quote"].parameters["required"]) == {"symbol"}
    assert set(tools["trading_history"].parameters["required"]) == {"symbol"}
    assert tools["trading_history"].parameters["properties"]["limit"]["default"] == 90


def test_trading_profile_handlers_roundtrip(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("CODEX_TRADING_HOME", str(tmp_path))
    selected = json.loads(trading_select_connection_handler("alpaca-paper-sdk"))
    assert selected["status"] == "ok"
    payload = json.loads(trading_connections_handler())
    assert payload["selected_profile"] == "alpaca-paper-sdk"
    assert all(profile["readonly"] for profile in payload["profiles"])
    assert "api_key" not in json.dumps(payload)


@pytest.mark.anyio
async def test_unknown_trading_profile_returns_structured_error() -> None:
    tools = await mcp.get_tools()
    result = await tools["trading_account"].run({"connection": "unknown-profile"})
    payload = json.loads(result.structured_content["result"])
    assert payload["status"] == "error"
    assert "unknown trading connector profile" in payload["error"]
