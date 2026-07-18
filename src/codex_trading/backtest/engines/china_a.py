from __future__ import annotations

import pandas as pd

from codex_trading.backtest.engines.base import BaseEngine


class ChinaAEngine(BaseEngine):
    def __init__(self, config: dict) -> None:
        super().__init__({**config, "leverage": 1.0})
        self.commission_rate = float(config.get("commission_rate", 0.00025))
        self.commission_min = float(config.get("commission_min", 5.0))
        self.stamp_tax = float(config.get("stamp_tax", 0.0005))
        self.transfer_fee = float(config.get("transfer_fee", 0.00001))
        self.slippage_rate = float(config.get("slippage", 0.001))

    def can_execute(
        self,
        symbol: str,
        direction: int,
        bar: pd.Series,
    ) -> bool:
        if direction == -1:
            return False
        if direction == 0:
            position = self.positions.get(symbol)
            if position is not None and _bar_date(bar) == position.entry_time.date():
                return False
        change = _calc_pct_change(bar)
        if change is not None:
            limit = _price_limit(symbol)
            if direction == 1 and change >= limit - 0.001:
                return False
            if direction == 0 and change <= -limit + 0.001:
                return False
        return True

    def round_size(self, raw_size: float, price: float) -> float:
        return max(int(raw_size / 100) * 100, 0)

    def calc_commission(
        self,
        size: float,
        price: float,
        direction: int,
        is_open: bool,
    ) -> float:
        notional = size * price
        commission = max(notional * self.commission_rate, self.commission_min)
        commission += notional * self.transfer_fee
        if not is_open:
            commission += notional * self.stamp_tax
        return commission

    def apply_slippage(self, price: float, direction: int) -> float:
        return price * (1 + direction * self.slippage_rate)


def _bar_date(bar: pd.Series):
    for column in ("trade_date", "date"):
        if column in bar.index:
            try:
                return pd.Timestamp(bar[column]).date()
            except Exception:
                pass
    if hasattr(bar.name, "date"):
        return bar.name.date()
    return None


def _calc_pct_change(bar: pd.Series) -> float | None:
    if "pct_chg" in bar.index and pd.notna(bar["pct_chg"]):
        return float(bar["pct_chg"]) / 100
    close = bar.get("close")
    previous = bar.get("pre_close")
    if close is not None and previous is not None and previous > 0:
        return (float(close) - float(previous)) / float(previous)
    return None


def _price_limit(symbol: str) -> float:
    code = symbol.split(".", 1)[0]
    if code.startswith(("300", "688")):
        return 0.20
    if code.startswith("8") and len(code) == 6:
        return 0.30
    return 0.10
