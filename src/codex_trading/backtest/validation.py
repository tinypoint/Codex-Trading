from __future__ import annotations

import numpy as np
import pandas as pd


def run_validation(
    config: dict[str, object],
    equity: pd.Series,
    *,
    seed: int = 0,
) -> dict[str, object]:
    settings = config.get("validation") or {}
    returns = equity.pct_change().dropna().to_numpy(dtype=float)
    result: dict[str, object] = {}
    if "monte_carlo" in settings:
        count = int(settings["monte_carlo"].get("n_simulations", 1000))
        rng = np.random.default_rng(seed)
        actual = _sharpe(returns)
        samples = np.array([_sharpe(rng.permutation(returns)) for _ in range(count)])
        result["monte_carlo"] = {
            "actual_sharpe": actual,
            "sharpe_p_value": float(np.mean(samples >= actual)),
            "n_simulations": count,
        }
    if "bootstrap" in settings:
        count = int(settings["bootstrap"].get("n_bootstrap", 1000))
        rng = np.random.default_rng(seed)
        samples = np.array(
            [_sharpe(rng.choice(returns, len(returns), replace=True)) for _ in range(count)]
        )
        result["bootstrap"] = {
            "sharpe_ci_lower": float(np.quantile(samples, 0.025)),
            "sharpe_ci_upper": float(np.quantile(samples, 0.975)),
            "n_bootstrap": count,
        }
    return result


def _sharpe(values):
    if len(values) < 2 or np.std(values, ddof=1) == 0:
        return 0.0
    return float(np.mean(values) / np.std(values, ddof=1) * np.sqrt(252))
