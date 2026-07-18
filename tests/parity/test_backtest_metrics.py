from __future__ import annotations

import pandas as pd
import pytest

from codex_trading.backtest.metrics import (
    calc_bars_per_year,
    calc_metrics,
    calc_trade_turnover_series,
    calc_turnover_series,
    win_rate_and_stats,
)
from codex_trading.backtest.models import TradeRecord


def _trade(pnl: float, holding_bars: int = 2) -> TradeRecord:
    return TradeRecord(
        symbol="AAPL.US",
        direction=1,
        entry_price=100,
        exit_price=101,
        entry_time=pd.Timestamp("2026-01-01"),
        exit_time=pd.Timestamp("2026-01-02"),
        size=1,
        leverage=1,
        pnl=pnl,
        pnl_pct=pnl / 100,
        exit_reason="signal",
        holding_bars=holding_bars,
        commission=0,
        entry_margin=100,
        exit_margin=101,
    )


def test_annualization_table_matches_baseline() -> None:
    assert calc_bars_per_year("1D", "tushare") == 252
    assert calc_bars_per_year("1D", "okx") == 365
    assert calc_bars_per_year("5m", "ccxt") == 365 * 288
    assert calc_bars_per_year("1H", "futu") == 252 * 4


def test_trade_stats_match_baseline_rounding() -> None:
    result = win_rate_and_stats([_trade(10), _trade(-5), _trade(-5), _trade(20)])
    assert result == {
        "win_rate": 0.5,
        "profit_loss_ratio": 3.0,
        "max_consecutive_loss": 2,
        "avg_holding_bars": 2.0,
        "profit_factor": 3.0,
    }


def test_position_turnover_matches_baseline_convention() -> None:
    positions = pd.DataFrame({"A": [0.0, 1.0, 0.0], "B": [0.0, 0.0, 1.0]})
    assert calc_turnover_series(positions).tolist() == pytest.approx([0.0, 0.5, 1.0])


def test_execution_turnover_and_metrics_match_baseline() -> None:
    index = pd.to_datetime(["2026-01-01", "2026-01-02"])
    equity = pd.Series([1000.0, 1010.0], index=index)
    trade = _trade(10)
    turnover = calc_trade_turnover_series([trade], equity)
    assert turnover.tolist() == pytest.approx([0.05, 0.05])

    metrics = calc_metrics(
        equity,
        [trade],
        1000.0,
        bars_per_year=252,
        turnover_series=turnover,
    )
    assert metrics["final_value"] == 1010.0
    assert metrics["total_return"] == pytest.approx(0.01)
    assert metrics["max_drawdown"] == 0.0
    assert metrics["trade_count"] == 1
    assert metrics["total_turnover"] == pytest.approx(0.1)


def test_empty_and_wiped_out_equity_are_finite() -> None:
    empty = calc_metrics(pd.Series(dtype=float), [], 1000.0)
    assert empty["final_value"] == 1000.0
    assert empty["trade_count"] == 0

    equity = pd.Series([1000.0, 0.0])
    result = calc_metrics(equity, [], 1000.0)
    assert result["annual_return"] == -1.0
