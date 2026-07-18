from __future__ import annotations

import pytest

from codex_trading.mcp.server import mcp


@pytest.mark.anyio
async def test_mcp_exposes_journal_and_shadow_tools() -> None:
    tools = await mcp.get_tools()
    assert {
        "analyze_trade_journal",
        "extract_shadow_strategy",
        "run_shadow_backtest",
        "render_shadow_report",
        "scan_shadow_signals",
    } <= set(tools)
    assert set(tools["analyze_trade_journal"].parameters["required"]) == {"file_path"}
    assert set(tools["extract_shadow_strategy"].parameters["required"]) == {"journal_path"}
    assert set(tools["run_shadow_backtest"].parameters["required"]) == {"shadow_id"}
    assert tools["run_shadow_backtest"].parameters["properties"]["source"]["default"] == "auto"


@pytest.mark.anyio
async def test_shadow_mcp_missing_profile_is_structured_error() -> None:
    tools = await mcp.get_tools()
    result = await tools["run_shadow_backtest"].run({"shadow_id": "shadow_missing"})
    assert result.structured_content == {
        "result": '{"status": "error", "error": "Shadow profile not found: shadow_missing"}'
    }
    assert '"status": "error"' in result.content[0].text
