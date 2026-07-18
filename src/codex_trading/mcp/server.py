from __future__ import annotations

from fastmcp import FastMCP

from codex_trading import __version__
from codex_trading.market_data.service import (
    DEFAULT_MAX_ROWS,
    fetch_market_data_json,
)

mcp = FastMCP("Codex Trading")


def health_check() -> dict[str, str]:
    """Return the transport-independent health payload."""
    return {"status": "ok", "version": __version__}


@mcp.tool
def health() -> dict[str, str]:
    """Return the local MCP server health and package version."""
    return health_check()


def get_market_data_handler(
    codes: list[str],
    start_date: str,
    end_date: str,
    source: str = "auto",
    interval: str = "1D",
    max_rows: int = DEFAULT_MAX_ROWS,
) -> str:
    """Transport-independent implementation of the market-data MCP contract."""
    return fetch_market_data_json(
        codes=codes,
        start_date=start_date,
        end_date=end_date,
        source=source,
        interval=interval,
        max_rows=max_rows,
    )


@mcp.tool
def get_market_data(
    codes: list[str],
    start_date: str,
    end_date: str,
    source: str = "auto",
    interval: str = "1D",
    max_rows: int = DEFAULT_MAX_ROWS,
) -> str:
    """Fetch OHLCV data through normalized market loaders.

    Set ``source="local"`` or prefix symbols with ``local:`` to fail closed
    against the configured Data Bridge. ``max_rows=0`` returns all rows.
    """
    return get_market_data_handler(
        codes,
        start_date,
        end_date,
        source,
        interval,
        max_rows,
    )


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
