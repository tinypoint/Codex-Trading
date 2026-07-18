from __future__ import annotations

import pandas as pd

from codex_trading.backtest.engines.base import BaseEngine
from codex_trading.backtest.engines.market_hooks import (
    crypto_funding_fee,
    crypto_should_liquidate,
)


class CryptoEngine(BaseEngine):
    def __init__(self, config: dict) -> None:
        super().__init__(config)
        self.maker_rate = float(config.get("maker_rate", 0.0002))
        self.taker_rate = float(config.get("taker_rate", 0.0005))
        self.slippage_rate = float(config.get("slippage", 0.0005))
        self.funding_rate = float(config.get("funding_rate", 0.0001))
        self._funding_applied: set[tuple[str, object, int]] = set()
        self._funding_daily_applied: set[tuple[str, object]] = set()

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

    def on_bar(self, symbol: str, bar: pd.Series, timestamp: pd.Timestamp) -> None:
        self.capital -= crypto_funding_fee(
            symbol,
            bar,
            timestamp,
            self.positions,
            self.funding_rate,
            self._funding_applied,
            self._funding_daily_applied,
        )
        if crypto_should_liquidate(symbol, bar, self.positions):
            position = self.positions.get(symbol)
            if position is not None:
                mark = float(bar.get("close", position.entry_price))
                self._active_symbol = symbol
                self._close(
                    symbol,
                    self.apply_slippage(mark, -position.direction),
                    timestamp,
                    "liquidation",
                )
