from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from codex_trading.backtest.optimizers.base import BaseOptimizer, inverse_volatility


class RiskParityOptimizer(BaseOptimizer):
    def _calc_weights(self, context: dict[str, Any]) -> np.ndarray:
        covariance = np.asarray(context["cov"], dtype=float)
        weights = inverse_volatility(covariance)
        for _ in range(200):
            contributions = weights * (covariance @ weights)
            target = contributions.sum() / len(weights)
            if target <= 1e-18 or not np.isfinite(contributions).all():
                return inverse_volatility(covariance)
            updated = self._normalize(weights * np.sqrt(target / np.maximum(contributions, 1e-18)))
            if np.max(np.abs(updated - weights)) < 1e-10:
                break
            weights = updated
        return weights


def optimize(
    returns: pd.DataFrame,
    positions: pd.DataFrame,
    dates: pd.DatetimeIndex,
    lookback: int = 60,
) -> pd.DataFrame:
    return RiskParityOptimizer(lookback=lookback).optimize(returns, positions, dates)
