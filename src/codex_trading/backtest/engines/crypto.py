from __future__ import annotations

import pandas as pd

from codex_trading.backtest.engines.base import BaseEngine


class CryptoEngine(BaseEngine):
    def __init__(self, config: dict) -> None:
        super().__init__(config)
        self.maker_rate = float(config.get("maker_rate", 0.0002))
        self.taker_rate = float(config.get("taker_rate", 0.0005))
        self.slippage_rate = float(config.get("slippage", 0.0005))

    def can_execute(
        self,
        symbol: str,
        direction: int,
        bar: pd.Series,
    ) -> bool:
        return True

    def round_size(self, raw_size: float, price: float) -> float:
        return round(max(raw_size, 0.0), 6)

    def calc_commission(
        self,
        size: float,
        price: float,
        direction: int,
        is_open: bool,
    ) -> float:
        return size * price * (self.taker_rate if is_open else self.maker_rate)

    def apply_slippage(self, price: float, direction: int) -> float:
        return price * (1 + direction * self.slippage_rate)
