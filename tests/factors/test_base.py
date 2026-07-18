from __future__ import annotations

import pandas as pd
import pytest

from codex_trading.factors.base import (
    Market,
    decay_linear,
    delta,
    rank,
    safe_div,
    scale,
    signed_power,
    ts_argmax,
    ts_argmin,
    ts_corr,
    ts_max,
    ts_mean,
    ts_min,
    ts_rank,
    ts_std,
    vwap,
)


def frame(rows: list[list[float]]) -> pd.DataFrame:
    return pd.DataFrame(
        rows,
        index=pd.date_range("2024-01-01", periods=len(rows)),
        columns=list("ABCD")[: len(rows[0])],
    )


def test_cross_sectional_rank_and_scale_match_baseline() -> None:
    values = frame([[1.0, 2.0, 3.0, 4.0]])
    assert rank(values).iloc[0].tolist() == [0.25, 0.5, 0.75, 1.0]
    assert scale(frame([[1.0, -2.0, 3.0, -4.0]])).abs().sum(axis=1).iloc[0] == pytest.approx(1.0)
    assert scale(frame([[0.0, 0.0]])).isna().all().all()


def test_rolling_operators_preserve_warmup_and_edges() -> None:
    values = frame([[1.0], [5.0], [3.0], [2.0]])
    assert ts_mean(values, 3).iloc[:2].isna().all().all()
    assert ts_std(values, 3).iloc[2, 0] == pytest.approx(2.0)
    assert ts_max(values, 3).iloc[3, 0] == 5.0
    assert ts_min(values, 3).iloc[3, 0] == 2.0
    assert ts_argmax(values, 3).iloc[3, 0] == 0.0
    assert ts_argmin(values, 3).iloc[3, 0] == 2.0
    assert ts_rank(frame([[1.0], [3.0], [2.0], [4.0]]), 3).iloc[3, 0] == 1.0


def test_lookahead_ban_and_decay_match_baseline() -> None:
    values = frame([[1.0], [2.0], [3.0]])
    with pytest.raises(ValueError, match="lookahead ban"):
        delta(values, 0)
    assert delta(values, 1).iloc[2, 0] == 1.0
    assert decay_linear(values, 3).iloc[2, 0] == pytest.approx(10 / 6)


def test_nan_inf_and_sign_policies_match_baseline() -> None:
    zero = frame([[0.0, 0.0]])
    assert safe_div(frame([[1.0, 2.0]]), zero).isna().all().all()
    output = signed_power(frame([[-4.0, 4.0]]), 0.5)
    assert output.iloc[0].tolist() == [-2.0, 2.0]
    constant = frame([[1.0], [1.0], [1.0]])
    assert ts_corr(constant, frame([[1.0], [2.0], [3.0]]), 3).isna().all().all()


def test_market_vwap_contract_matches_baseline() -> None:
    panel = {
        "open": frame([[10.0]]),
        "high": frame([[12.0]]),
        "low": frame([[8.0]]),
        "close": frame([[11.0]]),
    }
    assert vwap(panel, Market.EQUITY_US).iloc[0, 0] == pytest.approx(10.25)
    cn = {"amount": frame([[10000.0]]), "volume": frame([[10.0]])}
    assert vwap(cn, Market.EQUITY_CN).iloc[0, 0] == pytest.approx(10_000_000 / 1001)
