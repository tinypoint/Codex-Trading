"""Connector-first trading operations used by CLI, MCP, and agent tools."""

from __future__ import annotations

from typing import Any

from codex_trading.trading.profiles import profile_by_id
from codex_trading.trading.types import TradingProfile

RUNNER_CAPABILITY = "runner.manage.requires_mandate"

#: Direct-SDK connectors (``broker_sdk`` transport) → their connector module.
#: Each module exposes a uniform read interface (``build_config``, ``check_status``,
#: ``get_account_snapshot``, ``get_positions``, ``get_open_orders``, ``get_quote``,
#: ``get_historical_bars``).
_SDK_CONNECTOR_MODULES = {
    "tiger": "codex_trading.trading.connectors.tiger.sdk",
    "longbridge": "codex_trading.trading.connectors.longbridge.sdk",
    "alpaca": "codex_trading.trading.connectors.alpaca.sdk",
    "okx": "codex_trading.trading.connectors.okx.sdk",
    "binance": "codex_trading.trading.connectors.binance.sdk",
    "futu": "codex_trading.trading.connectors.futu.sdk",
    "dhan": "codex_trading.trading.connectors.dhan.sdk",
    "shoonya": "codex_trading.trading.connectors.shoonya.sdk",
    "trading212": "codex_trading.trading.connectors.trading212.sdk",
}


def _sdk_module(connector: str):
    """Import the SDK connector module for a ``broker_sdk`` connector key."""
    import importlib

    path = _SDK_CONNECTOR_MODULES.get(connector)
    if path is None:
        raise ValueError(f"no SDK connector module for '{connector}'")
    return importlib.import_module(path)


def check_connection(profile_id: str | None = None, **overrides: Any) -> dict[str, Any]:
    """Check a connector profile without mutating broker state."""
    profile = profile_by_id(profile_id)
    if profile.transport == "local_tws":
        from codex_trading.trading.connectors.ibkr.local import check_local_status

        cfg = _ibkr_config(profile, overrides)
        report = check_local_status(cfg)
        report["profile_id"] = profile.id
        report["connector"] = profile.connector
        report["environment"] = profile.environment
        report["transport"] = profile.transport
        return report

    if profile.transport == "broker_sdk":
        module = _sdk_module(profile.connector)
        report = module.check_status(module.build_config(profile.config, overrides))
        report["profile_id"] = profile.id
        report["connector"] = profile.connector
        report["environment"] = profile.environment
        report["transport"] = profile.transport
        return report

    return _remote_status(profile)


def get_account(profile_id: str | None = None, **overrides: Any) -> dict[str, Any]:
    """Read account summary for a connector profile."""
    profile = profile_by_id(profile_id)
    if profile.transport == "local_tws":
        from codex_trading.trading.connectors.ibkr.local import get_account_snapshot

        return _with_profile(profile, get_account_snapshot(_ibkr_config(profile, overrides)))
    if profile.transport == "broker_sdk":
        module = _sdk_module(profile.connector)
        return _with_profile(
            profile, module.get_account_snapshot(module.build_config(profile.config, overrides))
        )
    return _call_remote(profile, "account", {})


def get_positions(profile_id: str | None = None, **overrides: Any) -> dict[str, Any]:
    """Read positions for a connector profile."""
    profile = profile_by_id(profile_id)
    if profile.transport == "local_tws":
        from codex_trading.trading.connectors.ibkr.local import get_positions as _get_positions

        return _with_profile(profile, _get_positions(_ibkr_config(profile, overrides)))
    if profile.transport == "broker_sdk":
        module = _sdk_module(profile.connector)
        return _with_profile(
            profile, module.get_positions(module.build_config(profile.config, overrides))
        )
    return _call_remote(profile, "positions", {})


def get_open_orders(
    profile_id: str | None = None,
    *,
    include_executions: bool = False,
    **overrides: Any,
) -> dict[str, Any]:
    """Read open orders for a connector profile."""
    profile = profile_by_id(profile_id)
    if profile.transport == "local_tws":
        from codex_trading.trading.connectors.ibkr.local import get_open_orders as _get_open_orders

        return _with_profile(
            profile,
            _get_open_orders(
                _ibkr_config(profile, overrides), include_executions=include_executions
            ),
        )
    if profile.transport == "broker_sdk":
        module = _sdk_module(profile.connector)
        return _with_profile(
            profile,
            module.get_open_orders(
                module.build_config(profile.config, overrides),
                include_executions=include_executions,
            ),
        )
    return _call_remote(profile, "orders", {})


def get_quote(
    symbol: str,
    profile_id: str | None = None,
    *,
    exchange: str = "SMART",
    currency: str = "USD",
    sec_type: str = "STK",
    **overrides: Any,
) -> dict[str, Any]:
    """Read a quote for a connector profile."""
    profile = profile_by_id(profile_id)
    if profile.transport == "local_tws":
        from codex_trading.trading.connectors.ibkr.local import get_quote as _get_quote

        return _with_profile(
            profile,
            _get_quote(
                symbol,
                config=_ibkr_config(profile, overrides),
                exchange=exchange,
                currency=currency,
                sec_type=sec_type,
            ),
        )
    if profile.transport == "broker_sdk":
        module = _sdk_module(profile.connector)
        return _with_profile(
            profile, module.get_quote(symbol, config=module.build_config(profile.config, overrides))
        )
    return _call_remote(profile, "quote", {"symbols": [symbol], "symbol": symbol})


def get_history(
    symbol: str,
    profile_id: str | None = None,
    *,
    exchange: str = "SMART",
    currency: str = "USD",
    sec_type: str = "STK",
    duration: str = "30 D",
    bar_size: str = "1 day",
    what_to_show: str = "TRADES",
    use_rth: bool = True,
    period: str = "1d",
    limit: int = 90,
    **overrides: Any,
) -> dict[str, Any]:
    """Read historical bars for a connector profile.

    ``duration``/``bar_size``/``what_to_show``/``use_rth`` are the IBKR
    (``local_tws``) vocabulary. ``period`` (e.g. ``1m``/``5m``/``1h``/``1d``)
    and ``limit`` are the generic vocabulary every ``broker_sdk`` connector
    understands and maps to its own SDK tokens.
    """
    profile = profile_by_id(profile_id)
    if profile.transport == "local_tws":
        from codex_trading.trading.connectors.ibkr.local import get_historical_bars

        return _with_profile(
            profile,
            get_historical_bars(
                symbol,
                config=_ibkr_config(profile, overrides),
                exchange=exchange,
                currency=currency,
                sec_type=sec_type,
                duration=duration,
                bar_size=bar_size,
                what_to_show=what_to_show,
                use_rth=use_rth,
            ),
        )
    if profile.transport == "broker_sdk":
        module = _sdk_module(profile.connector)
        return _with_profile(
            profile,
            module.get_historical_bars(
                symbol,
                config=module.build_config(profile.config, overrides),
                period=period,
                limit=limit,
            ),
        )
    return _unsupported(profile, "history.read")


def _with_profile(profile: TradingProfile, payload: dict[str, Any]) -> dict[str, Any]:
    """Add connector profile metadata to an operation payload."""
    result = dict(payload)
    result["profile_id"] = profile.id
    result["connector"] = profile.connector
    result["environment"] = profile.environment
    result["transport"] = profile.transport
    return result


def _ibkr_config(profile: TradingProfile, overrides: dict[str, Any]):
    """Build an IBKR local config from a trading profile and call overrides."""
    from codex_trading.trading.connectors.ibkr.local import (
        IBKRLocalConfig,
        config_path,
        load_config,
    )

    default_cfg = IBKRLocalConfig.from_mapping(profile.config)
    base = load_config()
    cfg = base if config_path().exists() and base.profile == default_cfg.profile else default_cfg
    return cfg.with_overrides(
        host=_clean(overrides.get("host")),
        port=_int_or_none(overrides.get("port")),
        client_id=_int_or_none(overrides.get("client_id")),
        account=_clean(overrides.get("account")),
    )


def _remote_status(profile: TradingProfile) -> dict[str, Any]:
    """Explain that remote MCP connectors belong in Codex configuration."""
    server_name = str(profile.config.get("server") or profile.connector)
    return {
        "status": "external_mcp_required",
        "profile_id": profile.id,
        "connector": profile.connector,
        "environment": profile.environment,
        "transport": profile.transport,
        "server": server_name,
        "capabilities": list(profile.capabilities),
        "readonly": True,
        "notes": profile.notes,
        "error": (
            "Configure this broker MCP directly in Codex; "
            "Codex-Trading does not proxy OAuth sessions."
        ),
    }


def _call_remote(
    profile: TradingProfile, operation: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    """Fail explicitly: Codex owns remote MCP transport and OAuth."""
    del arguments
    status = _remote_status(profile)
    status["operation"] = operation
    return status


def _unsupported(profile: TradingProfile, capability: str) -> dict[str, Any]:
    """Return a standard unsupported-capability payload."""
    return {
        "status": "error",
        "profile_id": profile.id,
        "connector": profile.connector,
        "environment": profile.environment,
        "transport": profile.transport,
        "error": (
            f"profile '{profile.id}' does not support {capability} "
            "through the generic trading tool yet"
        ),
        "capabilities": list(profile.capabilities),
    }


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _int_or_none(value: Any) -> int | None:
    if value in (None, ""):
        return None
    return int(value)
