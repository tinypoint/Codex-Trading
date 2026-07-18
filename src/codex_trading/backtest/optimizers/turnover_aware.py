from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from codex_trading.backtest.optimizers.base import BaseOptimizer, inverse_volatility


class TurnoverAwareOptimizer(BaseOptimizer):
    """Deterministic turnover shrinkage with optional per-name exposure caps."""

    def __init__(
        self,
        lookback: int = 60,
        risk_aversion: float = 1,
        turnover_penalty: float = 0,
        max_per_name: float | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(lookback, **kwargs)
        if max_per_name is not None and not 0 < float(max_per_name) <= 1:
            raise ValueError("max_per_name must be in (0, 1]")
        self.risk_aversion = float(risk_aversion)
        self.turnover_penalty = float(turnover_penalty)
        self.max_per_name = float(max_per_name) if max_per_name is not None else None
        self._previous: dict[str, float] = {}
        self.realized_turnover: list[float] = []

    def _calc_weights(self, context: dict[str, Any]) -> np.ndarray:
        active = context["active"]
        target = inverse_volatility(context["cov"])
        previous = np.array([self._previous.get(code, 0) for code in active], dtype=float)
        previous = target if previous.sum() <= 1e-12 else self._normalize(previous)
        shrinkage = self.turnover_penalty / (self.turnover_penalty + max(self.risk_aversion, 1e-12))
        weights = self._normalize((1 - shrinkage) * target + shrinkage * previous)
        if self.max_per_name is not None:
            weights = _project_with_cap(weights, self.max_per_name)
        new = {code: float(weights[index]) for index, code in enumerate(active)}
        names = set(new) | set(self._previous)
        self.realized_turnover.append(
            0.5 * sum(abs(new.get(code, 0) - self._previous.get(code, 0)) for code in names)
        )
        self._previous = new
        return weights


def _project_with_cap(weights: np.ndarray, cap: float) -> np.ndarray:
    if len(weights) * cap < 1 - 1e-12:
        raise ValueError("max_per_name is infeasible for active asset count")
    result = np.zeros_like(weights)
    remaining = np.ones(len(weights), dtype=bool)
    budget = 1.0
    source = weights.copy()
    while remaining.any():
        allocation = source[remaining]
        allocation = allocation / allocation.sum() * budget
        over = allocation > cap
        indices = np.flatnonzero(remaining)
        if not over.any():
            result[indices] = allocation
            break
        capped = indices[over]
        result[capped] = cap
        remaining[capped] = False
        budget = 1 - result.sum()
    return result


def optimize(
    returns: pd.DataFrame,
    positions: pd.DataFrame,
    dates: pd.DatetimeIndex,
    **params: Any,
) -> pd.DataFrame:
    return TurnoverAwareOptimizer(**params).optimize(returns, positions, dates)
