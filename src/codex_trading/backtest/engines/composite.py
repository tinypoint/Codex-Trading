from __future__ import annotations

import re

import pandas as pd

from codex_trading.backtest.engines.base import BaseEngine
from codex_trading.backtest.engines.china_a import ChinaAEngine
from codex_trading.backtest.engines.china_futures import ChinaFuturesEngine
from codex_trading.backtest.engines.crypto import CryptoEngine
from codex_trading.backtest.engines.global_equity import GlobalEquityEngine
from codex_trading.backtest.engines.global_futures import GlobalFuturesEngine

_CHINA_FUTURES_EXCHANGES = {"CFFEX", "SHFE", "DCE", "ZCE", "INE", "GFEX"}


def detect_market(symbol: str) -> str:
    upper = symbol.upper()
    if re.match(r"^\d{6}\.(SZ|SH|BJ)$", upper):
        return "china_a"
    if upper.endswith("-USDT") or "/USDT" in upper:
        return "crypto"
    if upper.endswith(".HK"):
        return "hk"
    if upper.endswith((".US", ".NS", ".BO")):
        return "equity"
    suffix = upper.rsplit(".", 1)[-1] if "." in upper else ""
    if suffix in _CHINA_FUTURES_EXCHANGES:
        return "china_futures"
    return "global_futures"


class CompositeEngine(BaseEngine):
    """Share capital and positions while routing rules per symbol."""

    def __init__(self, config: dict, codes: list[str] | None = None) -> None:
        super().__init__(config)
        symbols = codes or config.get("codes") or []
        markets = {detect_market(symbol) for symbol in symbols}
        self.rules: dict[str, BaseEngine] = {}
        for market in markets:
            if market == "china_a":
                rule: BaseEngine = ChinaAEngine(config)
            elif market == "crypto":
                rule = CryptoEngine(config)
            elif market == "china_futures":
                rule = ChinaFuturesEngine(config)
            elif market == "global_futures":
                rule = GlobalFuturesEngine(config)
            else:
                rule = GlobalEquityEngine(config, market="hk" if market == "hk" else "us")
            self.rules[market] = rule

    def _rule_for(self, symbol: str) -> BaseEngine:
        rule = self.rules[detect_market(symbol)]
        rule.positions = self.positions
        rule._active_symbol = symbol
        return rule

    def can_execute(self, symbol: str, direction: int, bar: pd.Series) -> bool:
        self._active_symbol = symbol
        return self._rule_for(symbol).can_execute(symbol, direction, bar)

    def round_size(self, raw_size: float, price: float) -> float:
        return self._rule_for(self._active_symbol).round_size(raw_size, price)

    def calc_commission(self, size: float, price: float, direction: int, is_open: bool) -> float:
        return self._rule_for(self._active_symbol).calc_commission(size, price, direction, is_open)

    def apply_slippage(self, price: float, direction: int) -> float:
        return self._rule_for(self._active_symbol).apply_slippage(price, direction)

    def _calc_pnl(
        self,
        symbol: str,
        direction: int,
        size: float,
        entry_price: float,
        exit_price: float,
    ) -> float:
        return self._rule_for(symbol)._calc_pnl(symbol, direction, size, entry_price, exit_price)

    def _calc_margin(self, symbol: str, size: float, price: float, leverage: float) -> float:
        return self._rule_for(symbol)._calc_margin(symbol, size, price, leverage)

    def _calc_raw_size(self, symbol: str, target_notional: float, price: float) -> float:
        return self._rule_for(symbol)._calc_raw_size(symbol, target_notional, price)

    def _leverage_for_symbol(self, symbol: str) -> float:
        return self._rule_for(symbol)._leverage_for_symbol(symbol)

    def on_bar(self, symbol: str, bar: pd.Series, timestamp: pd.Timestamp) -> None:
        rule = self._rule_for(symbol)
        rule.capital = self.capital
        rule.trades = self.trades
        rule._bar_idx = self._bar_idx
        rule.on_bar(symbol, bar, timestamp)
        self.capital = rule.capital
