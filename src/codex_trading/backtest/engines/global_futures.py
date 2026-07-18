from __future__ import annotations

import re

import pandas as pd

from codex_trading.backtest.engines.futures_base import FuturesBaseEngine

_MULTIPLIER = {
    "ES": 50,
    "MES": 5,
    "NQ": 20,
    "MNQ": 2,
    "YM": 5,
    "CL": 1_000,
    "NG": 10_000,
    "GC": 100,
    "MGC": 10,
    "SI": 5_000,
    "ZC": 50,
    "ZS": 50,
    "ZW": 50,
    "6E": 125_000,
}


def _extract_product(symbol: str) -> str:
    code = symbol.split(".", 1)[0].upper()
    match = re.match(r"([A-Z0-9]+?)(?:[FGHJKMNQUVXZ]\d{1,4}|\d{4})?$", code)
    return match.group(1) if match else code


class GlobalFuturesEngine(FuturesBaseEngine):
    def __init__(self, config: dict) -> None:
        super().__init__({**config, "leverage": float(config.get("leverage", 10.0))})
        self.slippage_rate = float(config.get("slippage", 0.0003))
        self.commission_per_contract = config.get("commission_per_contract")

    def can_execute(self, symbol: str, direction: int, bar: pd.Series) -> bool:
        del symbol, direction, bar
        return True

    def round_size(self, raw_size: float, price: float) -> float:
        return max(int(raw_size), 0)

    def calc_commission(self, size: float, price: float, direction: int, is_open: bool) -> float:
        del price, direction, is_open
        rate = float(self.commission_per_contract or 2.50)
        return size * rate

    def apply_slippage(self, price: float, direction: int) -> float:
        return price * (1 + direction * self.slippage_rate)

    def get_contract_multiplier(self, symbol: str) -> float:
        return float(_MULTIPLIER.get(_extract_product(symbol), 50))
