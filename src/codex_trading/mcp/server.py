from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path

from fastmcp import FastMCP

from codex_trading import __version__
from codex_trading.journal.analysis import analyze_trade_journal as analyze_journal
from codex_trading.market_data.service import (
    DEFAULT_MAX_ROWS,
    fetch_market_data_json,
)
from codex_trading.mcp.data import register_data_tools
from codex_trading.mcp.research import register_research_tools
from codex_trading.mcp.trading import register_trading_tools
from codex_trading.shadow_account.backtester import (
    load_cached_result,
)
from codex_trading.shadow_account.backtester import (
    run_shadow_backtest as run_shadow,
)
from codex_trading.shadow_account.extractor import extract_shadow_profile
from codex_trading.shadow_account.models import AttributionBreakdown, ShadowBacktestResult
from codex_trading.shadow_account.reporter import render_shadow_report as render_report
from codex_trading.shadow_account.scanner import scan_today_signals
from codex_trading.shadow_account.storage import load_profile, save_profile

mcp = FastMCP("Codex Trading")
register_data_tools(mcp)
register_research_tools(mcp)
register_trading_tools(mcp)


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


@mcp.tool
def analyze_trade_journal(
    file_path: str,
    analysis_type: str = "full",
    filter_expr: str = "",
) -> str:
    """Analyze a CSV/Excel broker journal and diagnose trading behavior."""
    return analyze_journal(file_path, analysis_type, filter_expr)


@mcp.tool
def extract_shadow_strategy(
    journal_path: str,
    min_support: int = 3,
    max_rules: int = 5,
) -> str:
    """Extract and persist replayable rules from profitable journal roundtrips."""
    try:
        profile = extract_shadow_profile(
            journal_path,
            min_support=min_support,
            max_rules=max_rules,
        )
        save_profile(profile)
    except (FileNotFoundError, ValueError) as exc:
        return _error(str(exc))
    return _ok(
        shadow_id=profile.shadow_id,
        profile_text=profile.profile_text,
        source_market=profile.source_market,
        profitable_roundtrips=profile.profitable_roundtrips,
        total_roundtrips=profile.total_roundtrips,
        typical_holding_days=list(profile.typical_holding_days),
        rules=[
            {
                "rule_id": rule.rule_id,
                "human_text": rule.human_text,
                "support_count": rule.support_count,
                "coverage_rate": rule.coverage_rate,
                "holding_days_range": list(rule.holding_days_range),
            }
            for rule in profile.rules
        ],
    )


@mcp.tool
def run_shadow_backtest(
    shadow_id: str,
    window_start: str = "",
    window_end: str = "",
    markets: list[str] | None = None,
    journal_path: str = "",
    source: str = "auto",
) -> str:
    """Backtest a persisted shadow across A-share/HK/US/crypto markets."""
    try:
        profile = load_profile(shadow_id)
    except FileNotFoundError as exc:
        return _error(str(exc))
    today = date.today()
    end = window_end or today.isoformat()
    start = window_start or (today - timedelta(days=365)).isoformat()
    requested = tuple(markets or ("china_a", "hk", "us", "crypto"))
    try:
        result = run_shadow(
            profile,
            window_start=start,
            window_end=end,
            markets=requested,
            journal_path=journal_path or None,
            source=source,
        )
    except Exception as exc:
        return _error(str(exc))
    return _ok(
        shadow_id=result.shadow_id,
        window=[start, end],
        markets=list(requested),
        per_market=result.per_market,
        combined=result.combined,
        shadow_total_pnl=result.shadow_total_pnl,
        real_total_pnl=result.real_total_pnl,
        delta_pnl=result.delta_pnl,
        attribution=asdict(result.attribution),
        equity_points=len(result.equity_curves.get("combined", [])),
    )


@mcp.tool
def render_shadow_report(
    shadow_id: str,
    include_today_signals: bool = True,
    output_dir: str = "",
) -> str:
    """Render an eight-section shadow HTML report and optional PDF."""
    try:
        profile = load_profile(shadow_id)
    except FileNotFoundError as exc:
        return _error(str(exc))
    result = load_cached_result(shadow_id) or _empty_shadow_result(shadow_id)
    signals = scan_today_signals(profile) if include_today_signals else []
    report = render_report(
        profile,
        result,
        today_signals=signals,
        output_dir=Path(output_dir).expanduser() if output_dir else None,
    )
    return _ok(
        shadow_id=shadow_id,
        html_path=report["html_path"],
        pdf_path=report["pdf_path"],
        engine=report["engine"],
        delta_pnl=result.delta_pnl,
    )


@mcp.tool
def scan_shadow_signals(
    shadow_id: str,
    target_date: str = "",
    per_market: int = 3,
) -> str:
    """Scan injected/available research bars for rules matching a shadow profile."""
    try:
        profile = load_profile(shadow_id)
    except FileNotFoundError as exc:
        return _error(str(exc))
    signals = scan_today_signals(
        profile,
        target_date=target_date or None,
        per_market=per_market,
    )
    return _ok(
        shadow_id=shadow_id,
        target_date=target_date or "today",
        matches=signals,
        disclaimer="Research use only - not investment advice.",
    )


def _empty_shadow_result(shadow_id: str) -> ShadowBacktestResult:
    return ShadowBacktestResult(
        shadow_id=shadow_id,
        per_market={},
        combined={},
        equity_curves={},
        attribution=AttributionBreakdown(0.0, 0.0, 0.0, 0.0, 0.0),
        shadow_total_pnl=0.0,
        real_total_pnl=0.0,
        delta_pnl=0.0,
    )


def _ok(**payload: object) -> str:
    return json.dumps({"status": "ok", **payload}, ensure_ascii=False, default=str)


def _error(message: str) -> str:
    return json.dumps({"status": "error", "error": message}, ensure_ascii=False)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
