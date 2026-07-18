from __future__ import annotations

import re

import pandas as pd

from codex_trading.backtest.engines.futures_base import FuturesBaseEngine

_MULTIPLIER = {
    "IF": 300,
    "IC": 200,
    "IH": 300,
    "IM": 200,
    "T": 10_000,
    "TF": 10_000,
    "au": 1_000,
    "ag": 15,
    "cu": 5,
    "rb": 10,
    "hc": 10,
    "i": 100,
    "j": 100,
    "jm": 60,
    "sc": 1_000,
}
_MARGIN_RATE = {
    "IF": 0.12,
    "IC": 0.14,
    "IH": 0.12,
    "IM": 0.14,
    "T": 0.02,
    "TF": 0.012,
    "au": 0.10,
    "ag": 0.12,
    "cu": 0.10,
    "rb": 0.11,
    "hc": 0.11,
    "i": 0.13,
    "j": 0.20,
    "jm": 0.20,
    "sc": 0.12,
}
_PRICE_LIMIT = {"IF": 0.10, "IC": 0.10, "IH": 0.10, "IM": 0.10}


def _extract_product(symbol: str) -> str:
    code = symbol.split(".", 1)[0]
    match = re.match(r"([A-Za-z]+)", code)
    product = match.group(1) if match else code
    return (
        product.upper()
        if product.upper() in {"IF", "IC", "IH", "IM", "T", "TF"}
        else product.lower()
    )


def _pct_change(bar: pd.Series) -> float | None:
    for current, previous in (("settle", "pre_settle"), ("close", "pre_close")):
        if pd.notna(bar.get(current)) and float(bar.get(previous, 0)) > 0:
            return (float(bar[current]) - float(bar[previous])) / float(bar[previous])
    value = bar.get("pct_chg")
    if pd.notna(value):
        raw = float(value)
        return raw / 100 if abs(raw) > 1 else raw
    return None


class ChinaFuturesEngine(FuturesBaseEngine):
    def __init__(self, config: dict) -> None:
        margin_override = config.get("margin_rate_override")
        codes = config.get("codes") or []
        product = _extract_product(codes[0]) if codes else ""
        margin = float(margin_override or _MARGIN_RATE.get(product, 0.10))
        super().__init__({**config, "leverage": 1.0 / margin})
        self.slippage_rate = float(config.get("slippage", 0.0005))
        self.margin_rate_override = float(margin_override) if margin_override else None
        self.commission_override = config.get("commission_override")

    def can_execute(self, symbol: str, direction: int, bar: pd.Series) -> bool:
        change = _pct_change(bar)
        if change is None:
            return True
        limit = _PRICE_LIMIT.get(_extract_product(symbol), 0.10)
        if direction == 1:
            return change < limit - 0.001
        if direction == -1:
            return change > -limit + 0.001
        position = self.positions.get(symbol)
        if position is None:
            return True
        return not (
            (position.direction == 1 and change <= -limit + 0.001)
            or (position.direction == -1 and change >= limit - 0.001)
        )

    def round_size(self, raw_size: float, price: float) -> float:
        return max(int(raw_size), 0)

    def calc_commission(self, size: float, price: float, direction: int, is_open: bool) -> float:
        del direction, is_open
        if self.commission_override is not None:
            return (
                size
                * price
                * self.get_contract_multiplier(self._active_symbol)
                * float(self.commission_override)
            )
        product = _extract_product(self._active_symbol)
        if product in {"IF", "IC", "IH", "IM"}:
            return size * price * self.get_contract_multiplier(self._active_symbol) * 0.000023
        return size * 5.0

    def apply_slippage(self, price: float, direction: int) -> float:
        return price * (1 + direction * self.slippage_rate)

    def get_contract_multiplier(self, symbol: str) -> float:
        return float(_MULTIPLIER.get(_extract_product(symbol), 10))

    def get_margin_rate(self, symbol: str) -> float:
        return float(_MARGIN_RATE.get(_extract_product(symbol), 0.10))

    def _leverage_for_symbol(self, symbol: str) -> float:
        rate = self.margin_rate_override or self.get_margin_rate(symbol)
        return 1.0 / rate
