from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view


class Market(StrEnum):
    EQUITY_US = "equity_us"
    EQUITY_CN = "equity_cn"
    EQUITY_HK = "equity_hk"
    EQUITY_IN = "equity_in"
    CRYPTO = "crypto"
    FUTURES = "futures"


@dataclass(frozen=True, slots=True)
class Alpha:
    id: str
    zoo: str
    module_path: str
    meta: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class AlphaCompute(Protocol):
    def __call__(self, panel: dict[str, pd.DataFrame]) -> pd.DataFrame: ...


def _as_float(frame: pd.DataFrame) -> pd.DataFrame:
    return frame if frame.dtypes.eq(np.float64).all() else frame.astype(np.float64)


def rank(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.rank(axis=1, method="average", pct=True, na_option="keep")


def zscore(frame: pd.DataFrame) -> pd.DataFrame:
    frame = _as_float(frame)
    mean = frame.mean(axis=1, skipna=True)
    standard_deviation = frame.std(axis=1, ddof=1, skipna=True)
    result = frame.sub(mean, axis=0).div(
        standard_deviation.where(standard_deviation > 0),
        axis=0,
    )
    return result.replace([np.inf, -np.inf], np.nan)


def scale(frame: pd.DataFrame, a: float = 1.0) -> pd.DataFrame:
    frame = _as_float(frame)
    absolute_sum = frame.abs().sum(axis=1, skipna=True).where(lambda value: value > 0)
    return frame.mul(a).div(absolute_sum, axis=0)


def ts_rank(frame: pd.DataFrame, n: int) -> pd.DataFrame:
    if n < 1:
        raise ValueError(f"ts_rank window must be >= 1, got {n}")
    values = frame.to_numpy(dtype=np.float64)
    rows, columns = values.shape
    if rows < n:
        return pd.DataFrame(np.nan, index=frame.index, columns=frame.columns)
    windows = sliding_window_view(values, window_shape=n, axis=0)
    last = windows[:, :, -1]
    nan_count = np.isnan(windows).sum(axis=2)
    valid = ~np.isnan(windows) & ~np.isnan(last)[:, :, None]
    less = np.sum(np.where(valid, windows < last[:, :, None], 0), axis=2)
    equal = np.sum(np.where(valid, windows == last[:, :, None], 0), axis=2)
    with np.errstate(divide="ignore", invalid="ignore"):
        percentile = (less + 0.5 * (equal + 1)) / (n - nan_count)
    percentile[np.isnan(last) | (nan_count > 0)] = np.nan
    result = np.full((rows, columns), np.nan)
    result[n - 1 :] = percentile
    return pd.DataFrame(result, index=frame.index, columns=frame.columns)


def ts_corr(x: pd.DataFrame, y: pd.DataFrame, n: int) -> pd.DataFrame:
    if n < 2:
        raise ValueError(f"ts_corr window must be >= 2, got {n}")
    columns = x.columns.union(y.columns)
    result = (
        _as_float(x)
        .reindex(columns=columns)
        .rolling(window=n, min_periods=n)
        .corr(_as_float(y).reindex(columns=columns))
    )
    return result.replace([np.inf, -np.inf], np.nan)


def ts_cov(x: pd.DataFrame, y: pd.DataFrame, n: int) -> pd.DataFrame:
    if n < 2:
        raise ValueError(f"ts_cov window must be >= 2, got {n}")
    columns = x.columns.union(y.columns)
    result = (
        _as_float(x)
        .reindex(columns=columns)
        .rolling(window=n, min_periods=n)
        .cov(_as_float(y).reindex(columns=columns))
    )
    return result.replace([np.inf, -np.inf], np.nan)


def ts_mean(frame: pd.DataFrame, n: int) -> pd.DataFrame:
    if n < 1:
        raise ValueError(f"ts_mean window must be >= 1, got {n}")
    return frame.rolling(window=n, min_periods=n).mean()


def ts_std(frame: pd.DataFrame, n: int) -> pd.DataFrame:
    if n < 2:
        raise ValueError(f"ts_std window must be >= 2, got {n}")
    return frame.rolling(window=n, min_periods=n).std(ddof=1)


def ts_max(frame: pd.DataFrame, n: int) -> pd.DataFrame:
    if n < 1:
        raise ValueError(f"ts_max window must be >= 1, got {n}")
    return frame.rolling(window=n, min_periods=n).max()


def ts_min(frame: pd.DataFrame, n: int) -> pd.DataFrame:
    if n < 1:
        raise ValueError(f"ts_min window must be >= 1, got {n}")
    return frame.rolling(window=n, min_periods=n).min()


def _argmax(array: np.ndarray) -> float:
    if np.isnan(array).all():
        return np.nan
    return float(np.argmax(np.where(np.isnan(array), -np.inf, array)))


def _argmin(array: np.ndarray) -> float:
    if np.isnan(array).all():
        return np.nan
    return float(np.argmin(np.where(np.isnan(array), np.inf, array)))


def ts_argmax(frame: pd.DataFrame, n: int) -> pd.DataFrame:
    if n < 1:
        raise ValueError(f"ts_argmax window must be >= 1, got {n}")
    return frame.rolling(window=n, min_periods=n).apply(_argmax, raw=True)


def ts_argmin(frame: pd.DataFrame, n: int) -> pd.DataFrame:
    if n < 1:
        raise ValueError(f"ts_argmin window must be >= 1, got {n}")
    return frame.rolling(window=n, min_periods=n).apply(_argmin, raw=True)


def delta(frame: pd.DataFrame, d: int) -> pd.DataFrame:
    if d < 1:
        raise ValueError(f"delta lag must be >= 1 (lookahead ban), got {d}")
    return frame - frame.shift(d)


def decay_linear(frame: pd.DataFrame, n: int) -> pd.DataFrame:
    if n < 1:
        raise ValueError(f"decay_linear window must be >= 1, got {n}")
    weights = np.arange(n, 0, -1, dtype=np.float64)
    weights /= weights.sum()
    values = frame.to_numpy(dtype=np.float64)
    rows, columns = values.shape
    if rows < n:
        return pd.DataFrame(np.nan, index=frame.index, columns=frame.columns)
    windows = sliding_window_view(values, window_shape=n, axis=0)
    nan_mask = np.isnan(windows).any(axis=2)
    dot = np.einsum(
        "ijk,k->ij",
        np.where(nan_mask[..., None], 0.0, windows),
        weights,
    )
    result = np.full((rows, columns), np.nan)
    result[n - 1 :] = np.where(nan_mask, np.nan, dot)
    return pd.DataFrame(result, index=frame.index, columns=frame.columns)


def signed_power(frame: pd.DataFrame, power: float) -> pd.DataFrame:
    values = frame.to_numpy(dtype=np.float64, na_value=np.nan)
    output = np.sign(values) * np.power(np.abs(values), power)
    return pd.DataFrame(output, index=frame.index, columns=frame.columns)


def safe_div(
    numerator: pd.DataFrame,
    denominator: pd.DataFrame,
    eps: float = 1e-12,
) -> pd.DataFrame:
    numerator = _as_float(numerator)
    denominator = _as_float(denominator)
    sign = np.sign(denominator.to_numpy(dtype=np.float64, na_value=np.nan))
    adjusted = denominator.to_numpy(dtype=np.float64, na_value=np.nan) + eps * sign
    result = numerator.div(
        pd.DataFrame(adjusted, index=denominator.index, columns=denominator.columns)
    )
    return result.replace([np.inf, -np.inf], np.nan)


def vwap(panel: dict[str, pd.DataFrame], market: Market | str) -> pd.DataFrame:
    if isinstance(market, str):
        market = Market(market)
    if "vwap" in panel:
        return panel["vwap"]
    if market is Market.EQUITY_CN:
        if "amount" not in panel or "volume" not in panel:
            raise KeyError("vwap(equity_cn) requires panel['amount'] and panel['volume']")
        return safe_div(
            panel["amount"] * 1000.0,
            panel["volume"] * 100.0 + 1.0,
        )
    required = ("open", "high", "low", "close")
    missing = [key for key in required if key not in panel]
    if missing:
        raise KeyError(f"vwap({market.value}) requires panel keys {required}; missing {missing}")
    return (panel["open"] + panel["high"] + panel["low"] + panel["close"]) / 4.0
