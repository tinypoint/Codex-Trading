from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd


def run_validation(
    config: dict[str, object],
    equity: pd.Series,
    trades: Sequence[Any] = (),
    initial_capital: float | None = None,
    *,
    bars_per_year: int = 252,
    seed: int = 42,
) -> dict[str, object]:
    settings = config.get("validation") or {}
    if not isinstance(settings, dict):
        return {}
    result: dict[str, object] = {}
    if "monte_carlo" in settings:
        options = settings["monte_carlo"] if isinstance(settings["monte_carlo"], dict) else {}
        result["monte_carlo"] = monte_carlo_test(
            trades,
            float(initial_capital or (equity.iloc[0] if len(equity) else 1)),
            int(options.get("n_simulations", 1000)),
            int(options.get("seed", seed)),
        )
    if "bootstrap" in settings:
        options = settings["bootstrap"] if isinstance(settings["bootstrap"], dict) else {}
        result["bootstrap"] = bootstrap_sharpe_ci(
            equity,
            int(options.get("n_bootstrap", 1000)),
            float(options.get("confidence", 0.95)),
            bars_per_year,
            int(options.get("seed", seed)),
        )
    if "walk_forward" in settings:
        options = settings["walk_forward"] if isinstance(settings["walk_forward"], dict) else {}
        result["walk_forward"] = walk_forward_analysis(
            equity,
            trades,
            int(options.get("n_windows", 5)),
            bars_per_year,
        )
    return result


def monte_carlo_test(
    trades: Sequence[Any],
    initial_capital: float,
    simulations: int = 1000,
    seed: int = 42,
) -> dict[str, object]:
    if simulations < 1:
        return {"error": "n_simulations must be >= 1", "p_value_sharpe": 1.0}
    if len(trades) < 3:
        return {"error": "need at least 3 trades", "p_value_sharpe": 1.0}
    pnls = np.array([float(_trade_value(trade, "pnl", 0)) for trade in trades])
    actual_sharpe, actual_drawdown = _path_metrics(pnls, initial_capital)
    rng = np.random.default_rng(seed)
    samples = np.array(
        [_path_metrics(rng.permutation(pnls), initial_capital) for _ in range(simulations)]
    )
    return {
        "actual_sharpe": round(actual_sharpe, 4),
        "actual_max_dd": round(actual_drawdown, 4),
        "p_value_sharpe": round(float(np.mean(samples[:, 0] >= actual_sharpe)), 4),
        "p_value_max_dd": round(float(np.mean(samples[:, 1] >= actual_drawdown)), 4),
        "simulated_sharpe_mean": round(float(samples[:, 0].mean()), 4),
        "simulated_sharpe_std": round(float(samples[:, 0].std()), 4),
        "simulated_sharpe_p5": round(float(np.percentile(samples[:, 0], 5)), 4),
        "simulated_sharpe_p95": round(float(np.percentile(samples[:, 0], 95)), 4),
        "n_simulations": simulations,
        "n_trades": len(trades),
    }


def _path_metrics(pnls: np.ndarray, initial_capital: float) -> tuple[float, float]:
    equity = initial_capital + np.cumsum(pnls)
    returns = np.diff(equity) / equity[:-1] if len(equity) > 1 else np.array([0.0])
    peaks = np.maximum.accumulate(equity)
    drawdown = (equity - peaks) / np.where(peaks > 0, peaks, 1)
    return _sharpe(returns), float(drawdown.min())


def bootstrap_sharpe_ci(
    equity: pd.Series,
    samples: int = 1000,
    confidence: float = 0.95,
    bars_per_year: int = 252,
    seed: int = 42,
) -> dict[str, object]:
    returns = equity.pct_change().dropna().to_numpy(dtype=float)
    if len(returns) < 5:
        return {"error": "need at least 5 return observations"}
    rng = np.random.default_rng(seed)
    values = np.array(
        [
            _sharpe(rng.choice(returns, len(returns), replace=True), bars_per_year)
            for _ in range(samples)
        ]
    )
    alpha = (1 - confidence) / 2
    return {
        "observed_sharpe": round(_sharpe(returns, bars_per_year), 4),
        "ci_lower": round(float(np.quantile(values, alpha)), 4),
        "ci_upper": round(float(np.quantile(values, 1 - alpha)), 4),
        "median_sharpe": round(float(np.median(values)), 4),
        "prob_positive": round(float(np.mean(values > 0)), 4),
        "confidence": confidence,
        "n_bootstrap": samples,
    }


def walk_forward_analysis(
    equity: pd.Series,
    trades: Sequence[Any],
    windows: int = 5,
    bars_per_year: int = 252,
) -> dict[str, object]:
    if windows < 1:
        return {"error": "n_windows must be >= 1"}
    if len(equity) < windows * 2:
        return {"error": f"need at least {windows * 2} bars for {windows} windows"}
    size = len(equity) // windows
    rows: list[dict[str, object]] = []
    for index in range(windows):
        start = index * size
        end = (index + 1) * size if index < windows - 1 else len(equity)
        window = equity.iloc[start:end]
        start_time = pd.Timestamp(window.index[0])
        end_time = pd.Timestamp(window.index[-1])
        window_trades = [
            trade
            for trade in trades
            if start_time <= pd.Timestamp(_trade_value(trade, "entry_time", start_time)) <= end_time
        ]
        pnls = [float(_trade_value(trade, "pnl", 0)) for trade in window_trades]
        returns = window.pct_change().dropna().to_numpy(dtype=float)
        drawdown = window / window.cummax() - 1
        rows.append(
            {
                "window": index + 1,
                "start": str(pd.Timestamp(start_time).date()),
                "end": str(pd.Timestamp(end_time).date()),
                "return": round(float(window.iloc[-1] / window.iloc[0] - 1), 6),
                "sharpe": round(_sharpe(returns, bars_per_year), 4),
                "max_dd": round(float(drawdown.min()), 6),
                "trades": len(window_trades),
                "win_rate": round(sum(pnl > 0 for pnl in pnls) / len(pnls), 4) if pnls else 0.0,
            }
        )
    returns = [float(row["return"]) for row in rows]
    sharpes = [float(row["sharpe"]) for row in rows]
    profitable = sum(value > 0 for value in returns)
    return {
        "n_windows": windows,
        "windows": rows,
        "profitable_windows": profitable,
        "consistency_rate": round(profitable / windows, 4),
        "return_mean": round(float(np.mean(returns)), 6),
        "return_std": round(float(np.std(returns)), 6),
        "sharpe_mean": round(float(np.mean(sharpes)), 4),
        "sharpe_std": round(float(np.std(sharpes)), 4),
    }


def _sharpe(values: np.ndarray, bars_per_year: int = 252) -> float:
    if len(values) < 2:
        return 0.0
    return float(np.mean(values) / (np.std(values) + 1e-10) * np.sqrt(bars_per_year))


def _trade_value(trade: Any, name: str, default: Any) -> Any:
    return trade.get(name, default) if isinstance(trade, dict) else getattr(trade, name, default)
