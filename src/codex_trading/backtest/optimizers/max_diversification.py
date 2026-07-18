from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from codex_trading.backtest.optimizers.base import BaseOptimizer, inverse_volatility


class MaxDiversificationOptimizer(BaseOptimizer):
    def _calc_weights(self, context: dict[str, Any]) -> np.ndarray:
        covariance = np.asarray(context["cov"], dtype=float)
        volatility = np.sqrt(np.maximum(np.diag(covariance), 0))
        if np.any(volatility < 1e-12):
            return self._equal_weight(len(volatility))
        try:
            weights = np.linalg.solve(covariance + np.eye(len(volatility)) * 1e-10, volatility)
        except np.linalg.LinAlgError:
            return inverse_volatility(covariance)
        return self._normalize(weights)


def optimize(
    returns: pd.DataFrame,
    positions: pd.DataFrame,
    dates: pd.DatetimeIndex,
    lookback: int = 60,
) -> pd.DataFrame:
    return MaxDiversificationOptimizer(lookback=lookback).optimize(returns, positions, dates)
