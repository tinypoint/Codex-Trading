from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from codex_trading.backtest.optimizers.base import BaseOptimizer, inverse_volatility


class EqualVolatilityOptimizer(BaseOptimizer):
    def _calc_weights(self, context: dict[str, Any]) -> np.ndarray:
        return inverse_volatility(context["cov"])


def optimize(
    returns: pd.DataFrame,
    positions: pd.DataFrame,
    dates: pd.DatetimeIndex,
    lookback: int = 60,
) -> pd.DataFrame:
    return EqualVolatilityOptimizer(lookback=lookback).optimize(returns, positions, dates)
