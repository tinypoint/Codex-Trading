from __future__ import annotations

import math
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd

from codex_trading.market_data.service import fetch_market_data

MarketFetcher = Callable[..., dict[str, Any]]
_TIME_KEYS = ("timestamp", "datetime", "date", "trade_date", "time", "index")


class CorrelationError(ValueError):
    pass


class CorrelationProviderError(RuntimeError):
    pass


def compute_correlation(
    codes: list[str],
    days: int,
    method: str,
    *,
    fetcher: MarketFetcher = fetch_market_data,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Fetch aligned close prices and return a finite daily-return correlation matrix."""
    if method not in {"pearson", "spearman"}:
        raise CorrelationError("method must be 'pearson' or 'spearman'")
    if not 7 <= days <= 365:
        raise CorrelationError("days must be between 7 and 365")
    labels = list(dict.fromkeys(code.strip() for code in codes if code.strip()))
    if not 2 <= len(labels) <= 20:
        raise CorrelationError("provide between 2 and 20 distinct asset codes")

    end = (now or datetime.now(UTC)).date()
    start = end - timedelta(days=days + 10)
    try:
        payload = fetcher(
            codes=labels,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            source="auto",
            interval="1D",
            max_rows=0,
        )
    except Exception as exc:
        raise CorrelationProviderError("market-data provider request failed") from exc
    unresolved = payload.get("_unresolved") or []
    if unresolved:
        raise CorrelationProviderError(
            f"market data unavailable for: {', '.join(str(code) for code in unresolved)}"
        )

    series: dict[str, pd.Series] = {}
    for code in labels:
        raw = payload.get(code)
        if not isinstance(raw, list):
            raise CorrelationProviderError(f"market data unavailable for: {code}")
        points: dict[pd.Timestamp, float] = {}
        for row in raw:
            if not isinstance(row, dict):
                continue
            timestamp = next((row.get(key) for key in _TIME_KEYS if row.get(key) is not None), None)
            try:
                close = float(row.get("close"))
                parsed = pd.Timestamp(timestamp)
            except (TypeError, ValueError):
                continue
            if math.isfinite(close) and not pd.isna(parsed):
                points[parsed] = close
        values = pd.Series(points, dtype=float).sort_index().tail(days + 1)
        if len(values) < 4:
            raise CorrelationError(f"{code} has fewer than 4 valid aligned price observations")
        series[code] = values

    prices = pd.DataFrame(series)
    returns = prices.pct_change(fill_method=None).replace([math.inf, -math.inf], math.nan)
    for left_index, left in enumerate(labels):
        for right in labels[left_index + 1 :]:
            overlap = returns[[left, right]].dropna()
            if len(overlap) < 3:
                raise CorrelationError(
                    f"{left} and {right} have fewer than 3 overlapping return observations"
                )
    matrix = returns.corr(method=method, min_periods=3).reindex(index=labels, columns=labels)
    values = matrix.to_numpy(dtype=float)
    if not all(math.isfinite(float(value)) for value in values.flat):
        raise CorrelationError("correlation is undefined for constant or non-finite series")
    return {
        "labels": labels,
        "matrix": [[round(float(value), 6) for value in row] for row in values],
        "method": method,
        "observations": int(returns.dropna(how="all").shape[0]),
    }
