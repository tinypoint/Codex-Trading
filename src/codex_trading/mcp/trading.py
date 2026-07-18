from __future__ import annotations

import json
from typing import Any

from fastmcp import FastMCP

from codex_trading.trading.profiles import (
    list_profiles,
    load_selected_profile_id,
    profile_by_id,
    save_selected_profile_id,
)
from codex_trading.trading.service import (
    check_connection,
    get_account,
    get_history,
    get_open_orders,
    get_positions,
    get_quote,
)


def register_trading_tools(mcp: FastMCP) -> None:
    """Register the first-release read-only connector surface."""

    @mcp.tool
    def trading_connections() -> str:
        """List broker profiles and indicate the locally selected profile."""
        return trading_connections_handler()

    @mcp.tool
    def trading_select_connection(connection: str) -> str:
        """Select a broker profile locally; this never mutates broker state."""
        return trading_select_connection_handler(connection)

    @mcp.tool
    def trading_check(connection: str = "") -> str:
        """Check connector configuration, SDK availability, and reachability."""
        return _call(check_connection, _connection(connection))

    @mcp.tool
    def trading_account(connection: str = "") -> str:
        """Read an account summary from the selected connector."""
        return _call(get_account, _connection(connection))

    @mcp.tool
    def trading_positions(connection: str = "") -> str:
        """Read current positions from the selected connector."""
        return _call(get_positions, _connection(connection))

    @mcp.tool
    def trading_orders(
        connection: str = "",
        include_executions: bool = False,
    ) -> str:
        """Read open orders and optionally recent executions."""
        return _call(
            get_open_orders,
            _connection(connection),
            include_executions=include_executions,
        )

    @mcp.tool
    def trading_quote(
        symbol: str,
        connection: str = "",
        exchange: str = "SMART",
        currency: str = "USD",
        sec_type: str = "STK",
    ) -> str:
        """Read a top-of-book quote snapshot."""
        return _call(
            get_quote,
            symbol,
            _connection(connection),
            exchange=exchange,
            currency=currency,
            sec_type=sec_type,
        )

    @mcp.tool
    def trading_history(
        symbol: str,
        connection: str = "",
        duration: str = "30 D",
        bar_size: str = "1 day",
        period: str = "1d",
        limit: int = 90,
    ) -> str:
        """Read broker historical bars using IBKR or generic SDK vocabulary."""
        return _call(
            get_history,
            symbol,
            _connection(connection),
            duration=duration,
            bar_size=bar_size,
            period=period,
            limit=limit,
        )


def trading_connections_handler() -> str:
    try:
        selected = load_selected_profile_id()
        return _json(
            {
                "status": "ok",
                "selected_profile": selected,
                "profiles": [
                    profile.to_dict(selected=profile.id == selected) for profile in list_profiles()
                ],
            }
        )
    except Exception as exc:
        return _error(exc)


def trading_select_connection_handler(connection: str) -> str:
    try:
        profile = profile_by_id(connection)
        path = save_selected_profile_id(profile.id)
        return _json(
            {
                "status": "ok",
                "selected_profile": profile.id,
                "path": str(path),
            }
        )
    except Exception as exc:
        return _error(exc)


def _call(function, *args: object, **kwargs: object) -> str:
    try:
        return _json(function(*args, **kwargs))
    except Exception as exc:
        return _error(exc)


def _connection(value: str) -> str | None:
    text = str(value or "").strip()
    return text or None


def _error(exc: Exception) -> str:
    return _json({"status": "error", "error": str(exc)})


def _json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str)
