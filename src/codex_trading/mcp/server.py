from __future__ import annotations

from fastmcp import FastMCP

from codex_trading import __version__

mcp = FastMCP("Codex Trading")


def health_check() -> dict[str, str]:
    """Return the transport-independent health payload."""
    return {"status": "ok", "version": __version__}


@mcp.tool
def health() -> dict[str, str]:
    """Return the local MCP server health and package version."""
    return health_check()


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
