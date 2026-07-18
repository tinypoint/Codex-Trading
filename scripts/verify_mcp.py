from __future__ import annotations

import asyncio

from codex_trading.mcp.server import mcp

EXPECTED_TOOLS = {"health", "get_market_data"}
FORBIDDEN_WRITE_TERMS = {"submit_order", "cancel_order", "modify_order", "place_order"}


async def verify() -> None:
    tools = await mcp.get_tools()
    names = set(tools)
    missing = EXPECTED_TOOLS - names
    forbidden = names & FORBIDDEN_WRITE_TERMS
    if missing:
        raise SystemExit(f"missing MCP tools: {sorted(missing)}")
    if forbidden:
        raise SystemExit(f"forbidden trading write tools exposed: {sorted(forbidden)}")
    print(f"MCP verification passed: {', '.join(sorted(names))}")


if __name__ == "__main__":
    asyncio.run(verify())
