from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

import codex_trading.market_data.loaders.local as local_loader
from codex_trading.mcp.server import get_market_data_handler, mcp


@pytest.mark.anyio
async def test_mcp_exposes_baseline_market_data_tool_name_and_schema() -> None:
    tools = await mcp.get_tools()
    assert "get_market_data" in tools
    schema = tools["get_market_data"].parameters
    assert set(schema["required"]) == {"codes", "start_date", "end_date"}
    assert schema["properties"]["source"]["default"] == "auto"
    assert schema["properties"]["interval"]["default"] == "1D"
    assert schema["properties"]["max_rows"]["default"] == 250


def test_handler_reads_local_fixture_without_network(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csv_path = tmp_path / "bars.csv"
    csv_path.write_text(
        "date,open,high,low,close,volume\n2026-01-01,10,11,9,10.5,1000\n",
        encoding="utf-8",
    )
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "sources": [
                    {
                        "symbol": "AAPL.US",
                        "type": "csv",
                        "path": str(csv_path),
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(local_loader, "_CONFIG_PATH", config_path)

    result = json.loads(
        get_market_data_handler(
            ["local:AAPL.US"],
            "2026-01-01",
            "2026-01-01",
        )
    )
    assert result["AAPL.US"][0]["close"] == 10.5
    assert "_unresolved" not in result
