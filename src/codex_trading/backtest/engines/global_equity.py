from __future__ import annotations

import pandas as pd

from codex_trading.backtest.engines.base import BaseEngine


class GlobalEquityEngine(BaseEngine):
    def __init__(self, config: dict, market: str = "us") -> None:
        super().__init__({**config, "leverage": config.get("leverage", 1.0)})
        self.market = market
        self.slippage_us = float(config.get("slippage_us", 0.0005))
        self.slippage_hk = float(config.get("slippage_hk", 0.001))
        self.hk_stamp_tax = float(config.get("hk_stamp_tax", 0.001))
        self.hk_commission = float(config.get("hk_commission", 0.00015))
        self.hk_levy = float(config.get("hk_levy", 0.0000565))
        self.hk_settlement = float(config.get("hk_settlement", 0.00002))

    def can_execute(
        self,
        symbol: str,
        direction: int,
        bar: pd.Series,
    ) -> bool:
        return True

    def round_size(self, raw_size: float, price: float) -> float:
        if self.market == "hk":
            return max(int(raw_size / 100) * 100, 0)
        return round(max(raw_size, 0.0), 2)

    def calc_commission(
        self,
        size: float,
        price: float,
        direction: int,
        is_open: bool,
    ) -> float:
        if self.market != "hk":
            return 0.0
        notional = size * price
        return notional * (
            self.hk_commission + self.hk_stamp_tax + self.hk_levy + self.hk_settlement
        )

    def apply_slippage(self, price: float, direction: int) -> float:
        rate = self.slippage_hk if self.market == "hk" else self.slippage_us
        return price * (1 + direction * rate)
