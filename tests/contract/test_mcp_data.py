from __future__ import annotations

import json

import pytest

from codex_trading.mcp.server import mcp

EXPECTED_REQUIRED = {
    "get_fund_flow": {"codes"},
    "get_dragon_tiger": {"date"},
    "get_northbound_flow": set(),
    "get_margin_trading": {"code"},
    "get_block_trades": {"code"},
    "get_shareholder_count": {"code"},
    "get_lockup_expiry": set(),
    "get_sector_info": set(),
    "get_research_reports": {"code"},
    "get_stock_news": set(),
    "get_sec_filings": {"ticker"},
    "get_financial_statements": {"code"},
    "get_options_chain": {"ticker"},
    "get_stock_profile": {"ticker"},
    "screen_market": {"market"},
    "search_symbol": {"query"},
    "get_macro_series": {"series_id"},
    "iwencai_search": {"query"},
}

EXPECTED_DEFAULTS = {
    "get_fund_flow": {"period": "daily", "days": 30},
    "get_northbound_flow": {"lookback_days": 30},
    "get_margin_trading": {"days": 30},
    "get_block_trades": {"days": 30},
    "get_shareholder_count": {"max_periods": 24},
    "get_lockup_expiry": {"horizon_days": 90},
    "get_sector_info": {"mode": "membership", "limit": 30},
    "get_research_reports": {"limit": 20},
    "get_stock_news": {"scope": "stock", "limit": 20},
    "get_sec_filings": {"limit": 20},
    "get_financial_statements": {"statement": "indicators", "period": "annual"},
    "screen_market": {"sort_by": "change_pct", "top_n": 30},
    "search_symbol": {"limit": 10},
    "get_macro_series": {"limit": 2000},
    "iwencai_search": {"limit": 20},
}


@pytest.mark.anyio
async def test_mcp_exposes_reviewed_data_allowlist_with_contracts() -> None:
    tools = await mcp.get_tools()
    assert set(tools) >= set(EXPECTED_REQUIRED)
    for name, required in EXPECTED_REQUIRED.items():
        assert set(tools[name].parameters.get("required", [])) == required
    for name, defaults in EXPECTED_DEFAULTS.items():
        properties = tools[name].parameters["properties"]
        for parameter, default in defaults.items():
            assert properties[parameter]["default"] == default


@pytest.mark.anyio
async def test_key_gated_mcp_tools_fail_closed_with_named_env_vars(monkeypatch) -> None:
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    monkeypatch.delenv("VIBE_TRADING_IWENCAI_KEY", raising=False)
    tools = await mcp.get_tools()

    macro_result = await tools["get_macro_series"].run({"series_id": "CPIAUCSL"})
    macro = json.loads(macro_result.structured_content["result"])
    assert macro["ok"] is False
    assert "FRED_API_KEY" in macro["error"]

    iwencai_result = await tools["iwencai_search"].run({"query": "银行股"})
    iwencai = json.loads(iwencai_result.structured_content["result"])
    assert iwencai["ok"] is False
    assert "VIBE_TRADING_IWENCAI_KEY" in iwencai["error"]


@pytest.mark.anyio
async def test_data_mcp_wrapper_uses_real_domain_projection(monkeypatch) -> None:
    from codex_trading.research.data_tools import market_screener_tool

    monkeypatch.setattr(
        market_screener_tool,
        "get_json",
        lambda *args, **kwargs: {
            "data": {
                "diff": [
                    {
                        "f12": "600519",
                        "f14": "贵州茅台",
                        "f2": 1500.0,
                        "f3": 2.5,
                        "f5": 12345,
                        "f6": 999999.0,
                        "f8": 0.5,
                    }
                ]
            }
        },
    )
    tools = await mcp.get_tools()
    result = await tools["screen_market"].run({"market": "a", "top_n": 1})
    payload = json.loads(result.structured_content["result"])
    assert payload["ok"] is True
    assert payload["source"] == "eastmoney"
    assert payload["data"]["rows"][0]["code"] == "600519"
