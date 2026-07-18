from __future__ import annotations

from fastmcp import FastMCP

from codex_trading.factors.report import run_factor_analysis
from codex_trading.research.backtest import run_backtest
from codex_trading.research.options import analyze_options as price_options
from codex_trading.research.patterns import run_pattern


def register_research_tools(mcp: FastMCP) -> None:
    """Register backtest, factor, options, and chart-pattern research tools."""

    @mcp.tool
    def backtest(run_dir: str) -> str:
        """Execute a validated run directory in an isolated local worker."""
        return run_backtest(run_dir)

    @mcp.tool
    def factor_analysis(
        factor_csv: str,
        return_csv: str,
        output_dir: str,
        n_groups: int = 5,
    ) -> str:
        """Compute factor IC/IR and quantile-group equity from aligned CSV inputs."""
        return run_factor_analysis(factor_csv, return_csv, output_dir, n_groups)

    @mcp.tool
    def analyze_options(
        spot: float,
        strike: float,
        expiry_days: int,
        risk_free_rate: float = 0.03,
        volatility: float = 0.25,
        option_type: str = "call",
    ) -> str:
        """Price a European call or put and calculate Black-Scholes Greeks."""
        return price_options(
            spot,
            strike,
            expiry_days,
            risk_free_rate,
            volatility,
            option_type,
        )

    @mcp.tool
    def pattern_recognition(run_dir: str) -> str:
        """Detect chart patterns in backtest OHLCV artifacts."""
        return run_pattern(run_dir)
