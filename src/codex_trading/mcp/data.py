from __future__ import annotations

import json
from typing import Any

from fastmcp import FastMCP

from codex_trading.research.data_tools.block_trades_tool import BlockTradesTool
from codex_trading.research.data_tools.dragon_tiger_tool import DragonTigerTool
from codex_trading.research.data_tools.financial_statements_tool import FinancialStatementsTool
from codex_trading.research.data_tools.fred_macro_tool import FredMacroTool
from codex_trading.research.data_tools.fund_flow_tool import FundFlowTool
from codex_trading.research.data_tools.iwencai_tool import IWenCaiSearchTool
from codex_trading.research.data_tools.lockup_expiry_tool import LockupExpiryTool
from codex_trading.research.data_tools.margin_trading_tool import MarginTradingTool
from codex_trading.research.data_tools.market_screener_tool import MarketScreenerTool
from codex_trading.research.data_tools.northbound_tool import NorthboundFlowTool
from codex_trading.research.data_tools.options_chain_tool import OptionsChainTool
from codex_trading.research.data_tools.research_reports_tool import ResearchReportsTool
from codex_trading.research.data_tools.sec_filings_tool import SecFilingsTool
from codex_trading.research.data_tools.sector_tool import SectorInfoTool
from codex_trading.research.data_tools.shareholder_count_tool import ShareholderCountTool
from codex_trading.research.data_tools.stock_news_tool import StockNewsTool
from codex_trading.research.data_tools.stock_profile_tool import StockProfileTool
from codex_trading.research.data_tools.symbol_search_tool import SymbolSearchTool


def register_data_tools(mcp: FastMCP) -> None:
    """Register read-only flow, fundamentals, news, and discovery tools."""

    @mcp.tool
    def get_fund_flow(codes: list[str], period: str = "daily", days: int = 30) -> str:
        """Fetch order-bucket capital flow for A-share, HK, or US symbols."""
        return _execute(FundFlowTool, codes=codes, period=period, days=days)

    @mcp.tool
    def get_dragon_tiger(date: str, code: str | None = None) -> str:
        """Fetch the A-share dragon-tiger board and optional brokerage seats."""
        return _execute(DragonTigerTool, date=date, **_optional(code=code))

    @mcp.tool
    def get_northbound_flow(lookback_days: int = 30) -> str:
        """Fetch realtime and historical Stock-Connect northbound flow."""
        return _execute(NorthboundFlowTool, lookback_days=lookback_days)

    @mcp.tool
    def get_margin_trading(code: str, days: int = 30) -> str:
        """Fetch A-share margin-financing and securities-lending balances."""
        return _execute(MarginTradingTool, code=code, days=days)

    @mcp.tool
    def get_block_trades(code: str, days: int = 30) -> str:
        """Fetch recent A-share block trades for one symbol."""
        return _execute(BlockTradesTool, code=code, days=days)

    @mcp.tool
    def get_shareholder_count(code: str, max_periods: int = 24) -> str:
        """Fetch quarterly A-share shareholder counts."""
        return _execute(ShareholderCountTool, code=code, max_periods=max_periods)

    @mcp.tool
    def get_lockup_expiry(code: str | None = None, horizon_days: int = 90) -> str:
        """Fetch one stock's unlock history or the market-wide upcoming calendar."""
        return _execute(LockupExpiryTool, horizon_days=horizon_days, **_optional(code=code))

    @mcp.tool
    def get_sector_info(
        code: str | None = None,
        mode: str = "membership",
        limit: int = 30,
    ) -> str:
        """Look up A-share board membership or industry-board rankings."""
        return _execute(SectorInfoTool, mode=mode, limit=limit, **_optional(code=code))

    @mcp.tool
    def get_research_reports(code: str, limit: int = 20) -> str:
        """Fetch A-share broker reports and consensus forecasts."""
        return _execute(ResearchReportsTool, code=code, limit=limit)

    @mcp.tool
    def get_stock_news(
        code: str | None = None,
        scope: str = "stock",
        limit: int = 20,
    ) -> str:
        """Fetch stock-specific or global financial headlines."""
        return _execute(StockNewsTool, scope=scope, limit=limit, **_optional(code=code))

    @mcp.tool
    def get_sec_filings(
        ticker: str,
        form: str | None = None,
        metric: str | None = None,
        limit: int = 20,
    ) -> str:
        """Fetch SEC EDGAR filings or one reported XBRL metric."""
        return _execute(
            SecFilingsTool,
            ticker=ticker,
            limit=limit,
            **_optional(form=form, metric=metric),
        )

    @mcp.tool
    def get_financial_statements(
        code: str,
        statement: str = "indicators",
        period: str = "annual",
    ) -> str:
        """Fetch balance, income, cashflow, or indicator report rows."""
        return _execute(FinancialStatementsTool, code=code, statement=statement, period=period)

    @mcp.tool
    def get_options_chain(ticker: str, expiration: int | None = None) -> str:
        """Fetch calls and puts for one Yahoo-listed expiration."""
        return _execute(OptionsChainTool, ticker=ticker, **_optional(expiration=expiration))

    @mcp.tool
    def get_stock_profile(ticker: str, sections: list[str] | None = None) -> str:
        """Fetch Yahoo valuation, ownership, estimate, and recommendation sections."""
        clean = [item.strip() for item in sections or [] if item.strip()]
        return _execute(StockProfileTool, ticker=ticker, **_optional(sections=clean or None))

    @mcp.tool
    def screen_market(market: str, sort_by: str = "change_pct", top_n: int = 30) -> str:
        """Rank A-share, US, or HK instruments by a market metric."""
        return _execute(MarketScreenerTool, market=market, sort_by=sort_by, top_n=top_n)

    @mcp.tool
    def search_symbol(query: str, limit: int = 10) -> str:
        """Resolve a ticker or company-name fragment across supported markets."""
        return _execute(SymbolSearchTool, query=query, limit=limit)

    @mcp.tool
    def get_macro_series(
        series_id: str,
        start_date: str | None = None,
        end_date: str | None = None,
        limit: int = 2000,
    ) -> str:
        """Fetch a FRED time series; requires FRED_API_KEY."""
        return _execute(
            FredMacroTool,
            series_id=series_id,
            limit=limit,
            **_optional(start_date=start_date, end_date=end_date),
        )

    @mcp.tool
    def iwencai_search(query: str, limit: int = 20) -> str:
        """Run a Chinese natural-language iWenCai stock screen; requires an access key."""
        return _execute(IWenCaiSearchTool, query=query, limit=limit)


def _execute(tool_class: type, **params: object) -> str:
    try:
        result = tool_class().execute(**params)
        if not isinstance(result, str):
            raise TypeError(f"{tool_class.__name__}.execute returned a non-string result")
        json.loads(result)
        return result
    except Exception as exc:
        return json.dumps(
            {"status": "error", "tool": getattr(tool_class, "name", "unknown"), "error": str(exc)},
            ensure_ascii=False,
        )


def _optional(**values: Any) -> dict[str, Any]:
    return {name: value for name, value in values.items() if value is not None}
