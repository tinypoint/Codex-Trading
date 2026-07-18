from __future__ import annotations

import pandas as pd

from codex_trading.backtest.models import Position

_TIERS = (
    (100_000, 0.004),
    (500_000, 0.006),
    (1_000_000, 0.01),
    (5_000_000, 0.02),
    (10_000_000, 0.05),
    (float("inf"), 0.10),
)
_FUNDING_HOURS = {0, 8, 16}


def crypto_funding_fee(
    symbol: str,
    bar: pd.Series,
    timestamp: pd.Timestamp,
    positions: dict[str, Position],
    funding_rate: float,
    applied: set[tuple[str, object, int]],
    daily_applied: set[tuple[str, object]],
) -> float:
    date = timestamp.date()
    if timestamp.hour in _FUNDING_HOURS:
        key = (symbol, date, timestamp.hour)
        if key in applied:
            return 0.0
        applied.add(key)
    else:
        key_daily = (symbol, date)
        if key_daily in daily_applied:
            return 0.0
        daily_applied.add(key_daily)
    position = positions.get(symbol)
    if position is None:
        return 0.0
    mark = float(bar.get("close", position.entry_price))
    return position.size * mark * funding_rate * position.direction


def crypto_should_liquidate(
    symbol: str,
    bar: pd.Series,
    positions: dict[str, Position],
) -> bool:
    position = positions.get(symbol)
    if position is None or position.leverage <= 1:
        return False
    mark = float(bar.get("close", position.entry_price))
    margin = position.size * position.entry_price / position.leverage
    unrealized = position.direction * position.size * (mark - position.entry_price)
    notional = position.size * mark
    maintenance = next(rate for maximum, rate in _TIERS if notional <= maximum)
    return margin + unrealized <= notional * maintenance
