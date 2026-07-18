from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from codex_trading.backtest.engines.base import apply_optimizer
from codex_trading.backtest.optimizers.equal_volatility import EqualVolatilityOptimizer
from codex_trading.backtest.optimizers.max_diversification import MaxDiversificationOptimizer
from codex_trading.backtest.optimizers.mean_variance import MeanVarianceOptimizer
from codex_trading.backtest.optimizers.risk_parity import RiskParityOptimizer
from codex_trading.backtest.optimizers.turnover_aware import TurnoverAwareOptimizer


def _inputs():
    dates = pd.date_range("2024-01-01", periods=12)
    returns = pd.DataFrame(
        {
            "LOW": [0.001, -0.001] * 6,
            "HIGH": [0.03, -0.02, 0.01, -0.04] * 3,
        },
        index=dates,
    )
    positions = pd.DataFrame(1.0, index=dates, columns=returns.columns)
    return dates, returns, positions


@pytest.mark.parametrize(
    "optimizer",
    [
        EqualVolatilityOptimizer(lookback=5),
        RiskParityOptimizer(lookback=5),
        MeanVarianceOptimizer(lookback=5),
        MaxDiversificationOptimizer(lookback=5),
        TurnoverAwareOptimizer(lookback=5, turnover_penalty=2),
    ],
)
def test_optimizers_return_long_only_simplex(optimizer):
    dates, returns, positions = _inputs()
    result = optimizer.optimize(returns, positions, dates)

    assert np.isfinite(result.to_numpy()).all()
    assert (result.iloc[-1] >= 0).all()
    assert result.iloc[-1].sum() == pytest.approx(1)


def test_equal_volatility_allocates_less_to_high_volatility_asset():
    dates, returns, positions = _inputs()
    result = EqualVolatilityOptimizer(lookback=5).optimize(returns, positions, dates)

    assert result.iloc[-1]["LOW"] > result.iloc[-1]["HIGH"]


def test_optimizer_is_causal_at_decision_bar():
    dates, returns, positions = _inputs()
    first = EqualVolatilityOptimizer(lookback=5).optimize(returns, positions, dates)
    changed = returns.copy()
    changed.loc[dates[-1]] = [100, -100]
    second = EqualVolatilityOptimizer(lookback=5).optimize(changed, positions, dates)

    pd.testing.assert_series_equal(first.loc[dates[-1]], second.loc[dates[-1]])


def test_turnover_cap_is_enforced_and_infeasible_cap_rejected():
    optimizer = TurnoverAwareOptimizer(lookback=5, max_per_name=0.6)
    weights = optimizer._calc_weights({"cov": np.diag([1.0, 4.0]), "active": ["A", "B"]})
    assert weights.max() <= 0.6 + 1e-12

    with pytest.raises(ValueError, match="infeasible"):
        TurnoverAwareOptimizer(lookback=5, max_per_name=0.4)._calc_weights(
            {"cov": np.eye(2), "active": ["A", "B"]}
        )


def test_configured_optimizer_registry_and_unknown_name():
    dates, returns, positions = _inputs()
    result = apply_optimizer(
        {"optimizer": "equal_volatility", "optimizer_params": {"lookback": 5}},
        returns,
        positions,
        dates,
    )
    assert result.iloc[-1]["LOW"] > result.iloc[-1]["HIGH"]

    with pytest.raises(ValueError, match="unknown optimizer"):
        apply_optimizer({"optimizer": "made_up"}, returns, positions, dates)
