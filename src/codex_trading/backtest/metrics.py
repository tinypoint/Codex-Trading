from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from codex_trading.backtest.models import TradeRecord

_TRADING_DAYS = {
    "tushare": 252,
    "yfinance": 252,
    "okx": 365,
    "akshare": 252,
    "ccxt": 365,
    "mootdx": 252,
    "futu": 252,
}
_BARS_PER_DAY = {
    "1m": {
        "tushare": 240,
        "okx": 1440,
        "yfinance": 390,
        "akshare": 240,
        "ccxt": 1440,
        "mootdx": 240,
        "futu": 240,
    },
    "5m": {
        "tushare": 48,
        "okx": 288,
        "yfinance": 78,
        "akshare": 48,
        "ccxt": 288,
        "mootdx": 48,
        "futu": 48,
    },
    "15m": {
        "tushare": 16,
        "okx": 96,
        "yfinance": 26,
        "akshare": 16,
        "ccxt": 96,
        "mootdx": 16,
        "futu": 16,
    },
    "30m": {
        "tushare": 8,
        "okx": 48,
        "yfinance": 13,
        "akshare": 8,
        "ccxt": 48,
        "mootdx": 8,
        "futu": 8,
    },
    "1H": {
        "tushare": 4,
        "okx": 24,
        "yfinance": 7,
        "akshare": 4,
        "ccxt": 24,
        "mootdx": 4,
        "futu": 4,
    },
    "4H": {
        "tushare": 1,
        "okx": 6,
        "yfinance": 2,
        "akshare": 1,
        "ccxt": 6,
        "mootdx": 1,
        "futu": 1,
    },
    "1D": {
        "tushare": 1,
        "okx": 1,
        "yfinance": 1,
        "akshare": 1,
        "ccxt": 1,
        "mootdx": 1,
        "futu": 1,
    },
}


def calc_bars_per_year(interval: str = "1D", source: str = "tushare") -> int:
    trading_days = _TRADING_DAYS.get(source, 252)
    bars_per_day = _BARS_PER_DAY.get(interval, {}).get(source, 1)
    return trading_days * bars_per_day


def win_rate_and_stats(trades: list[TradeRecord]) -> dict[str, float]:
    if not trades:
        return {
            "win_rate": 0.0,
            "profit_loss_ratio": 0.0,
            "max_consecutive_loss": 0,
            "avg_holding_bars": 0.0,
            "profit_factor": 0.0,
        }
    wins = [trade.pnl for trade in trades if trade.pnl > 0]
    losses = [trade.pnl for trade in trades if trade.pnl < 0]
    average_win = float(np.mean(wins)) if wins else 0.0
    average_loss = abs(float(np.mean(losses))) if losses else 1e-10
    ratio = average_win / average_loss if average_loss > 1e-10 else 0.0
    gross_profit = sum(wins) if wins else 0.0
    gross_loss = abs(sum(losses)) if losses else 1e-10
    profit_factor = gross_profit / gross_loss if gross_loss > 1e-10 else 0.0
    maximum_consecutive = 0
    current_consecutive = 0
    for trade in trades:
        if trade.pnl < 0:
            current_consecutive += 1
            maximum_consecutive = max(maximum_consecutive, current_consecutive)
        else:
            current_consecutive = 0
    holding_bars = [trade.holding_bars for trade in trades if trade.holding_bars > 0]
    average_holding = float(np.mean(holding_bars)) if holding_bars else 0.0
    return {
        "win_rate": len(wins) / len(trades),
        "profit_loss_ratio": round(ratio, 4),
        "max_consecutive_loss": maximum_consecutive,
        "avg_holding_bars": round(average_holding, 1),
        "profit_factor": round(profit_factor, 4),
    }


def by_symbol_stats(trades: list[TradeRecord]) -> dict[str, dict[str, Any]]:
    groups: dict[str, list[TradeRecord]] = {}
    for trade in trades:
        groups.setdefault(trade.symbol, []).append(trade)
    result: dict[str, dict[str, Any]] = {}
    for symbol, symbol_trades in groups.items():
        pnls = [trade.pnl for trade in symbol_trades]
        wins = [pnl for pnl in pnls if pnl > 0]
        result[symbol] = {
            "count": len(symbol_trades),
            "win_rate": round(len(wins) / len(symbol_trades), 4),
            "total_pnl": round(sum(pnls), 2),
            "avg_pnl": round(float(np.mean(pnls)), 2) if pnls else 0.0,
        }
    return result


def by_exit_reason_stats(trades: list[TradeRecord]) -> dict[str, dict[str, Any]]:
    groups: dict[str, list[TradeRecord]] = {}
    for trade in trades:
        groups.setdefault(trade.exit_reason, []).append(trade)
    return {
        reason: {
            "count": len(reason_trades),
            "total_pnl": round(sum(trade.pnl for trade in reason_trades), 2),
        }
        for reason, reason_trades in groups.items()
    }


def calc_turnover_series(positions: pd.DataFrame) -> pd.Series:
    if positions is None or positions.empty:
        return pd.Series(dtype=float)
    filled = positions.fillna(0.0)
    previous = filled.shift(1).fillna(0.0)
    return 0.5 * (filled - previous).abs().sum(axis=1)


def calc_trade_turnover_series(
    trades: list[TradeRecord],
    equity_curve: pd.Series,
) -> pd.Series:
    if equity_curve is None or equity_curve.empty:
        return pd.Series(dtype=float)
    traded_margin = pd.Series(0.0, index=equity_curve.index, dtype=float)
    for trade in trades:
        for timestamp, margin in (
            (trade.entry_time, trade.entry_margin),
            (trade.exit_time, trade.exit_margin),
        ):
            try:
                margin_value = float(margin)
            except (TypeError, ValueError):
                continue
            if timestamp in traded_margin.index and np.isfinite(margin_value) and margin_value > 0:
                traded_margin.loc[timestamp] += margin_value
    denominator = 2.0 * equity_curve.abs().replace(0.0, np.nan)
    return (traded_margin / denominator).replace([np.inf, -np.inf], np.nan).fillna(0.0)


def calc_metrics(
    equity_curve: pd.Series,
    trades: list[TradeRecord],
    initial_cash: float,
    bars_per_year: int | None = 252,
    bench_ret: pd.Series | None = None,
    positions: pd.DataFrame | None = None,
    turnover_series: pd.Series | None = None,
) -> dict[str, Any]:
    if len(equity_curve) == 0:
        return _empty_metrics(initial_cash)
    count = len(equity_curve)
    if bars_per_year is None:
        calendar_days = (equity_curve.index[-1] - equity_curve.index[0]).days
        years = calendar_days / 365.25 if calendar_days > 0 else 1.0
        annual_bars = int(count / years) if years > 0 else 252
    else:
        annual_bars = bars_per_year
    portfolio_return = equity_curve.pct_change().fillna(0.0)
    total_return = float(equity_curve.iloc[-1] / initial_cash - 1)
    growth = 1 + total_return
    annual_return = -1.0 if growth <= 0 else float(growth ** (annual_bars / max(count, 1)) - 1)
    volatility = float(portfolio_return.std()) if len(portfolio_return) > 1 else 0.0
    sharpe = float(portfolio_return.mean() / (volatility + 1e-10) * np.sqrt(annual_bars))
    peak = equity_curve.cummax()
    drawdown = (equity_curve - peak) / peak.replace(0, 1)
    maximum_drawdown = float(drawdown.min())
    calmar = annual_return / abs(maximum_drawdown) if abs(maximum_drawdown) > 1e-10 else 0.0
    downside = portfolio_return[portfolio_return < 0]
    downside_std = float(downside.std()) if len(downside) > 1 else 1e-10
    sortino = float(portfolio_return.mean() / (downside_std + 1e-10) * np.sqrt(annual_bars))
    trade_stats = win_rate_and_stats(trades)
    turnover = (
        turnover_series.reindex(equity_curve.index).fillna(0.0).clip(lower=0.0)
        if turnover_series is not None
        else calc_turnover_series(positions)
        if positions is not None
        else pd.Series(dtype=float)
    )
    average_turnover = float(turnover.mean()) if len(turnover) else 0.0
    total_turnover = float(turnover.sum()) if len(turnover) else 0.0
    benchmark_return = 0.0
    excess_return = 0.0
    information_ratio = 0.0
    if bench_ret is not None and len(bench_ret) > 0:
        benchmark_return = float((1 + bench_ret).prod() - 1)
        excess_return = total_return - benchmark_return
        active_return = portfolio_return - bench_ret.reindex(portfolio_return.index).fillna(0.0)
        active_std = float(active_return.std()) if len(active_return) > 1 else 0.0
        information_ratio = float(
            active_return.mean() / (active_std + 1e-10) * np.sqrt(annual_bars)
        )
    return {
        "final_value": float(equity_curve.iloc[-1]),
        "total_return": total_return,
        "annual_return": annual_return,
        "max_drawdown": maximum_drawdown,
        "sharpe": sharpe,
        "calmar": round(calmar, 4),
        "sortino": round(sortino, 4),
        "win_rate": trade_stats["win_rate"],
        "profit_loss_ratio": trade_stats["profit_loss_ratio"],
        "profit_factor": trade_stats["profit_factor"],
        "max_consecutive_loss": trade_stats["max_consecutive_loss"],
        "avg_holding_days": trade_stats["avg_holding_bars"],
        "trade_count": len(trades),
        "benchmark_return": round(benchmark_return, 6),
        "excess_return": round(excess_return, 6),
        "information_ratio": round(information_ratio, 4),
        "avg_turnover": round(average_turnover, 6),
        "total_turnover": round(total_turnover, 6),
    }


def _empty_metrics(initial_cash: float) -> dict[str, Any]:
    return {
        "final_value": initial_cash,
        "total_return": 0,
        "annual_return": 0,
        "max_drawdown": 0,
        "sharpe": 0,
        "calmar": 0,
        "sortino": 0,
        "win_rate": 0,
        "profit_loss_ratio": 0,
        "profit_factor": 0,
        "max_consecutive_loss": 0,
        "avg_holding_days": 0,
        "trade_count": 0,
        "benchmark_return": 0,
        "excess_return": 0,
        "information_ratio": 0,
        "avg_turnover": 0.0,
        "total_turnover": 0.0,
    }
