from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import pandas as pd

from codex_trading.artifacts.json_io import write_strict_json
from codex_trading.backtest.metrics import (
    by_exit_reason_stats,
    by_symbol_stats,
    calc_metrics,
    calc_trade_turnover_series,
)
from codex_trading.backtest.models import EquitySnapshot, Position, TradeRecord
from codex_trading.backtest.run_card import write_run_card
from codex_trading.backtest.validation import run_validation

_OPTIMIZERS = {
    "equal_volatility": "codex_trading.backtest.optimizers.equal_volatility",
    "risk_parity": "codex_trading.backtest.optimizers.risk_parity",
    "mean_variance": "codex_trading.backtest.optimizers.mean_variance",
    "max_diversification": "codex_trading.backtest.optimizers.max_diversification",
    "turnover_aware": "codex_trading.backtest.optimizers.turnover_aware",
}


def apply_optimizer(
    config: dict[str, Any],
    returns: pd.DataFrame,
    targets: pd.DataFrame,
    dates: pd.DatetimeIndex,
) -> pd.DataFrame:
    name = config.get("optimizer")
    if not name:
        return targets
    module_name = _OPTIMIZERS.get(str(name))
    if module_name is None:
        raise ValueError(f"unknown optimizer: {name}")
    import importlib

    module = importlib.import_module(module_name)
    params = config.get("optimizer_params") or {}
    if not isinstance(params, dict):
        raise TypeError("optimizer_params must be an object")
    return module.optimize(returns, targets, dates, **params)


def _market(code: str) -> str:
    if code.endswith((".US", ".HK", ".NS", ".BO")):
        return "equity"
    if code.endswith("-USDT") or "/" in code:
        return "crypto"
    return "other"


def align_signals(
    data_map: dict[str, pd.DataFrame],
    signal_map: dict[str, pd.Series],
    codes: list[str],
) -> tuple[pd.DatetimeIndex, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Preserve baseline next-bar-open alignment and gross-weight normalization."""
    all_dates: set[pd.Timestamp] = set()
    for code in codes:
        all_dates.update(data_map[code].index)
    dates = pd.DatetimeIndex(sorted(all_dates))
    close = pd.DataFrame(index=dates, columns=codes, dtype=float)
    for code in codes:
        close[code] = data_map[code]["close"].reindex(dates)
    fill_limit = 10 if len({_market(code) for code in codes}) > 1 else 5
    close = close.ffill(limit=fill_limit)
    all_nan = [code for code in codes if close[code].isna().all()]
    codes = [code for code in codes if code not in all_nan]
    if not codes:
        raise ValueError("All symbols have no data in the requested date range")
    close = close[codes]
    positions = pd.DataFrame(0.0, index=dates, columns=codes)
    for code in codes:
        own_dates = data_map[code].index
        raw = signal_map[code].reindex(own_dates).fillna(0.0).clip(-1.0, 1.0)
        shifted = raw.shift(1).fillna(0.0)
        positions[code] = shifted.reindex(dates).ffill(limit=fill_limit).fillna(0.0)
    returns = close.pct_change().fillna(0.0)
    scale = positions.abs().sum(axis=1).clip(lower=1.0)
    return dates, close, positions.div(scale, axis=0), returns


class BaseEngine(ABC):
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self.initial_capital = float(config.get("initial_cash", 1_000_000))
        self.default_leverage = float(config.get("leverage", 1.0))
        self.capital = self.initial_capital
        self.positions: dict[str, Position] = {}
        self.trades: list[TradeRecord] = []
        self.equity_snapshots: list[EquitySnapshot] = []
        self._bar_idx = 0
        self._active_symbol = ""

    @abstractmethod
    def can_execute(
        self,
        symbol: str,
        direction: int,
        bar: pd.Series,
    ) -> bool: ...

    @abstractmethod
    def round_size(self, raw_size: float, price: float) -> float: ...

    @abstractmethod
    def calc_commission(
        self,
        size: float,
        price: float,
        direction: int,
        is_open: bool,
    ) -> float: ...

    @abstractmethod
    def apply_slippage(self, price: float, direction: int) -> float: ...

    def on_bar(
        self,
        symbol: str,
        bar: pd.Series,
        timestamp: pd.Timestamp,
    ) -> None:
        """Apply market-specific within-bar hooks."""
        del symbol, bar, timestamp

    def _calc_pnl(
        self,
        symbol: str,
        direction: int,
        size: float,
        entry_price: float,
        exit_price: float,
    ) -> float:
        del symbol
        return direction * size * (exit_price - entry_price)

    def _calc_margin(
        self,
        symbol: str,
        size: float,
        price: float,
        leverage: float,
    ) -> float:
        del symbol
        return size * price / leverage

    def _calc_raw_size(self, symbol: str, target_notional: float, price: float) -> float:
        del symbol
        return target_notional / price

    def _leverage_for_symbol(self, symbol: str) -> float:
        del symbol
        return self.default_leverage

    def _equity(self, close: pd.DataFrame, timestamp: pd.Timestamp) -> float:
        value = self.capital
        for position in self.positions.values():
            price = self._safe_price(
                close,
                timestamp,
                position.symbol,
                position.entry_price,
            )
            margin = self._calc_margin(
                position.symbol,
                position.size,
                position.entry_price,
                position.leverage,
            )
            pnl = self._calc_pnl(
                position.symbol,
                position.direction,
                position.size,
                position.entry_price,
                price,
            )
            value += margin + pnl
        return value

    def _open(
        self,
        symbol: str,
        weight: float,
        frame: pd.DataFrame,
        timestamp: pd.Timestamp,
        equity: float,
    ) -> None:
        direction = 1 if weight > 0 else -1
        bar = frame.loc[timestamp]
        if not self.can_execute(symbol, direction, bar):
            return
        raw_price = float(bar.get("open", bar["close"]))
        self._active_symbol = symbol
        price = self.apply_slippage(raw_price, direction)
        leverage = self._leverage_for_symbol(symbol)
        desired = abs(weight) * equity * leverage
        raw_size = self._calc_raw_size(symbol, desired, price)
        size = self.round_size(raw_size, price)
        commission = self.calc_commission(
            size,
            price,
            direction,
            is_open=True,
        )
        margin = self._calc_margin(symbol, size, price, leverage)
        if margin + commission > self.capital:
            low, high = 0.0, 1.0
            for _ in range(50):
                scale = (low + high) / 2
                candidate = self.round_size(raw_size * scale, price)
                candidate_commission = self.calc_commission(
                    candidate,
                    price,
                    direction,
                    is_open=True,
                )
                candidate_margin = self._calc_margin(symbol, candidate, price, leverage)
                if candidate_margin + candidate_commission <= self.capital + 1e-9:
                    low = scale
                    size = candidate
                    margin = candidate_margin
                    commission = candidate_commission
                else:
                    high = scale
        if size <= 0 or margin + commission > self.capital + 1e-9:
            return
        self.capital -= margin + commission
        self.positions[symbol] = Position(
            symbol=symbol,
            direction=direction,
            entry_price=price,
            entry_time=timestamp,
            size=size,
            leverage=leverage,
            entry_bar_idx=self._bar_idx,
            entry_commission=commission,
        )

    def _close(
        self,
        symbol: str,
        price: float,
        timestamp: pd.Timestamp,
        reason: str,
    ) -> None:
        position = self.positions.pop(symbol, None)
        if position is None:
            return
        pnl = self._calc_pnl(
            symbol,
            position.direction,
            position.size,
            position.entry_price,
            price,
        )
        margin = self._calc_margin(
            symbol,
            position.size,
            position.entry_price,
            position.leverage,
        )
        exit_margin = self._calc_margin(symbol, position.size, price, position.leverage)
        self._active_symbol = symbol
        exit_commission = self.calc_commission(
            position.size,
            price,
            position.direction,
            is_open=False,
        )
        self.capital += margin + pnl - exit_commission
        self.trades.append(
            TradeRecord(
                symbol=symbol,
                direction=position.direction,
                entry_price=position.entry_price,
                exit_price=price,
                entry_time=position.entry_time,
                exit_time=timestamp,
                size=position.size,
                leverage=position.leverage,
                pnl=pnl,
                pnl_pct=pnl / margin * 100 if margin > 1e-9 else 0.0,
                exit_reason=reason,
                holding_bars=max(self._bar_idx - position.entry_bar_idx, 0),
                commission=position.entry_commission + exit_commission,
                entry_margin=margin,
                exit_margin=exit_margin,
            )
        )

    def execute(
        self,
        dates: pd.DatetimeIndex,
        data_map: dict[str, pd.DataFrame],
        close: pd.DataFrame,
        targets: pd.DataFrame,
        codes: list[str],
    ) -> None:
        for index, timestamp in enumerate(dates):
            self._bar_idx = index
            equity = self._equity(close, timestamp)
            weights = {
                code: float(targets.at[timestamp, code])
                for code in codes
                if code in targets.columns
            }
            for code in codes:
                position = self.positions.get(code)
                target = weights.get(code, 0.0)
                target_direction = 1 if target > 1e-9 else -1 if target < -1e-9 else 0
                if (
                    position is not None
                    and (target_direction == 0 or target_direction != position.direction)
                    and timestamp in data_map[code].index
                ):
                    bar = data_map[code].loc[timestamp]
                    if self.can_execute(code, 0, bar):
                        raw = float(bar.get("open", bar["close"]))
                        self._close(
                            code,
                            self.apply_slippage(raw, -position.direction),
                            timestamp,
                            "signal",
                        )
            for code in sorted(codes):
                target = weights.get(code, 0.0)
                if (
                    abs(target) > 1e-9
                    and code not in self.positions
                    and timestamp in data_map[code].index
                ):
                    self._open(code, target, data_map[code], timestamp, equity)
            for code in codes:
                if timestamp in data_map[code].index:
                    self.on_bar(code, data_map[code].loc[timestamp], timestamp)
            snapshot_equity = self._equity(close, timestamp)
            unrealized = (
                snapshot_equity
                - self.capital
                - sum(
                    self._calc_margin(
                        position.symbol,
                        position.size,
                        position.entry_price,
                        position.leverage,
                    )
                    for position in self.positions.values()
                )
            )
            self.equity_snapshots.append(
                EquitySnapshot(
                    timestamp=timestamp,
                    capital=self.capital,
                    unrealized=unrealized,
                    equity=snapshot_equity,
                    positions=len(self.positions),
                )
            )
        if len(dates):
            timestamp = dates[-1]
            for code, position in list(self.positions.items()):
                self._active_symbol = code
                raw = self._safe_price(
                    close,
                    timestamp,
                    code,
                    position.entry_price,
                )
                self._close(
                    code,
                    self.apply_slippage(raw, -position.direction),
                    timestamp,
                    "end_of_backtest",
                )
            self.equity_snapshots[-1] = EquitySnapshot(
                timestamp=timestamp,
                capital=self.capital,
                unrealized=0.0,
                equity=self.capital,
                positions=0,
            )

    def run_backtest(
        self,
        config: dict[str, Any],
        loader: Any,
        signal_engine: Any,
        run_dir: Path,
        bars_per_year: int = 252,
    ) -> dict[str, Any]:
        codes = config.get("codes", [])
        data_map = loader.fetch(
            codes,
            config.get("start_date", ""),
            config.get("end_date", ""),
            fields=config.get("extra_fields") or None,
            interval=config.get("interval", "1D"),
        )
        if not data_map:
            raise ValueError("No data fetched")
        signal_map = signal_engine.generate(data_map)
        if not isinstance(signal_map, dict):
            raise TypeError("SignalEngine.generate() must return a dict")
        for code, signal in signal_map.items():
            if not isinstance(signal, pd.Series):
                raise TypeError(
                    f"SignalEngine.generate() returned {type(signal).__name__} "
                    f"for {code!r}; expected pandas Series"
                )
        valid_codes = sorted(code for code in signal_map if code in data_map)
        if not valid_codes:
            raise ValueError("No valid signals generated")
        dates, close, targets, returns = align_signals(
            data_map,
            signal_map,
            valid_codes,
        )
        valid_codes = [code for code in valid_codes if code in targets.columns]
        targets = apply_optimizer(config, returns, targets, dates)
        self.execute(dates, data_map, close, targets, valid_codes)
        equity = pd.Series(
            [snapshot.equity for snapshot in self.equity_snapshots],
            index=[snapshot.timestamp for snapshot in self.equity_snapshots],
        )
        benchmark_return = returns.mean(axis=1) if returns.shape[1] else pd.Series(0.0, index=dates)
        benchmark_equity = self.initial_capital * (1 + benchmark_return).cumprod()
        turnover = calc_trade_turnover_series(self.trades, equity)
        metrics = calc_metrics(
            equity,
            self.trades,
            self.initial_capital,
            bars_per_year,
            benchmark_return,
            targets,
            turnover_series=turnover,
        )
        metrics["by_symbol"] = by_symbol_stats(self.trades)
        metrics["by_exit_reason"] = by_exit_reason_stats(self.trades)
        validation = run_validation(
            config,
            equity,
            self.trades,
            self.initial_capital,
            bars_per_year=bars_per_year,
            seed=int(config.get("seed", 42)),
        )
        self.write_artifacts(
            run_dir,
            data_map,
            dates,
            equity,
            benchmark_equity,
            benchmark_return,
            targets,
            metrics,
            validation,
        )
        write_run_card(
            run_dir,
            config,
            metrics,
            data_sources=[str(getattr(loader, "name", config.get("source", "")))],
            strategy_path=run_dir / "code" / "signal_engine.py",
            warnings=config.get("content_filter_warnings") or None,
        )
        return metrics

    def write_artifacts(
        self,
        run_dir: Path,
        data_map: dict[str, pd.DataFrame],
        dates: pd.DatetimeIndex,
        equity: pd.Series,
        benchmark_equity: pd.Series,
        benchmark_return: pd.Series,
        targets: pd.DataFrame,
        metrics: dict[str, Any],
        validation: dict[str, object],
    ) -> None:
        output = run_dir / "artifacts"
        output.mkdir(parents=True, exist_ok=True)
        for code, frame in data_map.items():
            frame.to_csv(output / f"ohlcv_{code}.csv")
        portfolio_return = equity.pct_change().fillna(0.0)
        peak = equity.cummax()
        drawdown = (equity - peak) / peak.replace(0, 1)
        equity_frame = pd.DataFrame(
            {
                "ret": portfolio_return,
                "equity": equity,
                "drawdown": drawdown,
                "benchmark_equity": benchmark_equity.reindex(dates),
                "active_ret": portfolio_return - benchmark_return.reindex(dates).fillna(0.0),
            },
            index=dates,
        )
        equity_frame.index.name = "timestamp"
        equity_frame.to_csv(output / "equity.csv")
        targets.index.name = "timestamp"
        targets.to_csv(output / "positions.csv")
        rows: list[dict[str, Any]] = []
        for trade in self.trades:
            rows.append(
                {
                    "timestamp": str(trade.entry_time.date()),
                    "code": trade.symbol,
                    "side": "buy" if trade.direction == 1 else "sell",
                    "price": round(trade.entry_price, 4),
                    "qty": round(trade.size, 6),
                    "reason": "signal",
                    "pnl": 0.0,
                    "holding_days": 0,
                    "return_pct": 0.0,
                }
            )
            rows.append(
                {
                    "timestamp": str(trade.exit_time.date()),
                    "code": trade.symbol,
                    "side": "sell" if trade.direction == 1 else "buy",
                    "price": round(trade.exit_price, 4),
                    "qty": round(trade.size, 6),
                    "reason": trade.exit_reason,
                    "pnl": round(trade.pnl, 4),
                    "holding_days": (trade.exit_time - trade.entry_time).days,
                    "return_pct": round(trade.pnl_pct, 2),
                }
            )
        columns = [
            "timestamp",
            "code",
            "side",
            "price",
            "qty",
            "reason",
            "pnl",
            "holding_days",
            "return_pct",
        ]
        pd.DataFrame(rows, columns=columns).to_csv(
            output / "trades.csv",
            index=False,
        )
        flat = {key: value for key, value in metrics.items() if not isinstance(value, dict)}
        pd.DataFrame([flat]).to_csv(output / "metrics.csv", index=False)
        if validation:
            write_strict_json(output / "validation.json", validation)

    @staticmethod
    def _safe_price(
        close: pd.DataFrame,
        timestamp: pd.Timestamp,
        symbol: str,
        fallback: float,
    ) -> float:
        if timestamp in close.index and symbol in close.columns:
            value = close.at[timestamp, symbol]
            if pd.notna(value):
                return float(value)
        return fallback
