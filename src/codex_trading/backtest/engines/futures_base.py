from __future__ import annotations

from abc import abstractmethod

from codex_trading.backtest.engines.base import BaseEngine


class FuturesBaseEngine(BaseEngine):
    """Base execution engine with contract-multiplier accounting."""

    @abstractmethod
    def get_contract_multiplier(self, symbol: str) -> float: ...

    def _calc_pnl(
        self,
        symbol: str,
        direction: int,
        size: float,
        entry_price: float,
        exit_price: float,
    ) -> float:
        return direction * size * self.get_contract_multiplier(symbol) * (exit_price - entry_price)

    def _calc_margin(
        self,
        symbol: str,
        size: float,
        price: float,
        leverage: float,
    ) -> float:
        return size * price * self.get_contract_multiplier(symbol) / leverage

    def _calc_raw_size(self, symbol: str, target_notional: float, price: float) -> float:
        return target_notional / (price * self.get_contract_multiplier(symbol))
