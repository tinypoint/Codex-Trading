from __future__ import annotations

import asyncio

from codex_trading.mcp.server import mcp

EXPECTED_TOOLS = {
    "health",
    "get_market_data",
    "analyze_trade_journal",
    "extract_shadow_strategy",
    "run_shadow_backtest",
    "render_shadow_report",
    "scan_shadow_signals",
    "backtest",
    "factor_analysis",
    "analyze_options",
    "pattern_recognition",
    "trading_connections",
    "trading_select_connection",
    "trading_check",
    "trading_account",
    "trading_positions",
    "trading_orders",
    "trading_quote",
    "trading_history",
}
FORBIDDEN_WRITE_TERMS = {"submit_order", "cancel_order", "modify_order", "place_order"}


async def verify() -> None:
    tools = await mcp.get_tools()
    names = set(tools)
    missing = EXPECTED_TOOLS - names
    forbidden = {name for name in names if any(term in name for term in FORBIDDEN_WRITE_TERMS)}
    if missing:
        raise SystemExit(f"missing MCP tools: {sorted(missing)}")
    if forbidden:
        raise SystemExit(f"forbidden trading write tools exposed: {sorted(forbidden)}")
    print(f"MCP verification passed: {', '.join(sorted(names))}")


if __name__ == "__main__":
    asyncio.run(verify())
