from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import numpy as np
import pandas as pd


class BaseOptimizer(ABC):
    """Causal rolling portfolio optimizer preserving each signal's sign."""

    def __init__(self, lookback: int = 60, **kwargs: Any) -> None:
        self.lookback = int(lookback)
        self.params = kwargs

    def optimize(
        self,
        returns: pd.DataFrame,
        positions: pd.DataFrame,
        dates: pd.DatetimeIndex,
    ) -> pd.DataFrame:
        codes = positions.columns.tolist()
        if len(codes) <= 1:
            return positions
        result = positions.copy()
        for index, timestamp in enumerate(dates):
            active = [code for code in codes if abs(positions.at[timestamp, code]) > 1e-9]
            if not active or index < self.lookback:
                continue
            window = returns.loc[returns.index < timestamp, active].tail(self.lookback)
            if len(window) < max(self.lookback // 2, 5):
                continue
            context = self._build_context(window, active)
            if context is None:
                continue
            weights = self._calc_weights(context)
            if len(weights) != len(active) or not np.isfinite(weights).all():
                continue
            for asset_index, code in enumerate(active):
                result.at[timestamp, code] = (
                    np.sign(positions.at[timestamp, code]) * weights[asset_index]
                )
        return result

    def _build_context(self, window: pd.DataFrame, active: list[str]) -> dict[str, Any] | None:
        covariance = window.cov().to_numpy()
        if not np.isfinite(covariance).all():
            return None
        return {"cov": covariance, "active": active}

    @abstractmethod
    def _calc_weights(self, context: dict[str, Any]) -> np.ndarray: ...

    @staticmethod
    def _normalize(weights: np.ndarray) -> np.ndarray:
        weights = np.maximum(np.asarray(weights, dtype=float), 0)
        total = weights.sum()
        return weights / total if total > 1e-12 else BaseOptimizer._equal_weight(len(weights))

    @staticmethod
    def _equal_weight(count: int) -> np.ndarray:
        return np.ones(count) / count if count else np.array([])


def inverse_volatility(covariance: np.ndarray) -> np.ndarray:
    volatility = np.sqrt(np.maximum(np.diag(covariance), 0))
    if np.any(volatility < 1e-12) or not np.isfinite(volatility).all():
        return BaseOptimizer._equal_weight(len(volatility))
    return BaseOptimizer._normalize(1 / volatility)
