from __future__ import annotations

import asyncio

from codex_trading.mcp.allowlist import EXPECTED_TOOLS, FORBIDDEN_WRITE_TERMS
from codex_trading.mcp.server import mcp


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
