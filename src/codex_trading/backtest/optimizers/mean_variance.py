from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from codex_trading.backtest.optimizers.base import BaseOptimizer, inverse_volatility


class MeanVarianceOptimizer(BaseOptimizer):
    def __init__(self, lookback: int = 60, risk_free: float = 0, **kwargs: Any) -> None:
        super().__init__(lookback, **kwargs)
        self.risk_free = float(risk_free)

    def _build_context(self, window: pd.DataFrame, active: list[str]) -> dict[str, Any] | None:
        context = super()._build_context(window, active)
        mean = window.mean().to_numpy()
        if context is None or not np.isfinite(mean).all():
            return None
        context["mu"] = mean
        return context

    def _calc_weights(self, context: dict[str, Any]) -> np.ndarray:
        covariance = np.asarray(context["cov"], dtype=float)
        excess = np.asarray(context["mu"], dtype=float) - self.risk_free
        regularized = covariance + np.eye(len(excess)) * 1e-10
        try:
            weights = np.linalg.solve(regularized, excess)
        except np.linalg.LinAlgError:
            return inverse_volatility(covariance)
        if np.max(weights) <= 0:
            return inverse_volatility(covariance)
        return self._normalize(weights)


def optimize(
    returns: pd.DataFrame,
    positions: pd.DataFrame,
    dates: pd.DatetimeIndex,
    lookback: int = 60,
    risk_free: float = 0,
) -> pd.DataFrame:
    return MeanVarianceOptimizer(lookback=lookback, risk_free=risk_free).optimize(
        returns, positions, dates
    )
