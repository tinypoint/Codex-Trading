from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from codex_trading.backtest.run_card import write_run_card
from codex_trading.backtest.validation import run_validation


def _cdf(value: float) -> float:
    return 0.5 * (1 + math.erf(value / math.sqrt(2)))


def _pdf(value: float) -> float:
    return math.exp(-(value**2) / 2) / math.sqrt(2 * math.pi)


def bs_price(
    spot: float,
    strike: float,
    years: float,
    risk_free: float,
    volatility: float,
    option_type: str = "call",
) -> float:
    if spot <= 0 or strike <= 0:
        raise ValueError("spot and strike must be positive")
    if option_type not in {"call", "put"}:
        raise ValueError("option_type must be 'call' or 'put'")
    if years <= 0 or volatility <= 0:
        return max(spot - strike, 0) if option_type == "call" else max(strike - spot, 0)
    root = math.sqrt(years)
    d1 = (math.log(spot / strike) + (risk_free + volatility**2 / 2) * years) / (volatility * root)
    d2 = d1 - volatility * root
    discounted = strike * math.exp(-risk_free * years)
    if option_type == "call":
        return spot * _cdf(d1) - discounted * _cdf(d2)
    return discounted * _cdf(-d2) - spot * _cdf(-d1)


def bs_greeks(
    spot: float,
    strike: float,
    years: float,
    risk_free: float,
    volatility: float,
    option_type: str = "call",
) -> dict[str, float]:
    if years <= 0 or volatility <= 0:
        call_delta = 1.0 if spot > strike else 0.0
        return {
            "delta": call_delta if option_type == "call" else call_delta - 1,
            "gamma": 0.0,
            "theta": 0.0,
            "vega": 0.0,
        }
    root = math.sqrt(years)
    d1 = (math.log(spot / strike) + (risk_free + volatility**2 / 2) * years) / (volatility * root)
    d2 = d1 - volatility * root
    density = _pdf(d1)
    delta = _cdf(d1) if option_type == "call" else _cdf(d1) - 1
    gamma = density / (spot * volatility * root)
    common = -(spot * density * volatility) / (2 * root)
    discounted = risk_free * strike * math.exp(-risk_free * years)
    theta = (
        common - discounted * _cdf(d2) if option_type == "call" else common + discounted * _cdf(-d2)
    )
    return {
        "delta": delta,
        "gamma": gamma,
        "theta": theta / 365,
        "vega": spot * density * root / 100,
    }


def historical_volatility(close: pd.Series, window: int = 30) -> pd.Series:
    volatility = np.log(close / close.shift(1)).rolling(window).std() * math.sqrt(252)
    fallback = float(volatility.dropna().iloc[0]) if len(volatility.dropna()) else 0.3
    return volatility.fillna(fallback).clip(lower=0.01)


@dataclass
class OptionPosition:
    option_type: str
    strike: float
    expiry: pd.Timestamp
    quantity: int
    entry_price: float
    entry_date: str
    underlying: str

    def years_left(self, timestamp: pd.Timestamp) -> float:
        return max((self.expiry - timestamp).days / 365, 0)

    def intrinsic(self, spot: float) -> float:
        return (
            max(spot - self.strike, 0) if self.option_type == "call" else max(self.strike - spot, 0)
        )


def run_options_backtest(
    config: dict[str, Any],
    loader: Any,
    signal_engine: Any,
    run_dir: Path,
    bars_per_year: int = 252,
) -> dict[str, Any]:
    codes = config.get("codes") or []
    data_map = loader.fetch(
        codes,
        config.get("start_date", ""),
        config.get("end_date", ""),
        interval=config.get("interval", "1D"),
    )
    if not data_map:
        raise ValueError("No data fetched")
    instructions = signal_engine.generate(data_map)
    if not isinstance(instructions, list):
        raise TypeError("options SignalEngine.generate() must return a list")
    by_date: dict[str, list[dict[str, Any]]] = {}
    for instruction in instructions:
        if not isinstance(instruction, dict):
            raise TypeError("each options instruction must be an object")
        by_date.setdefault(str(instruction.get("date", "")), []).append(instruction)

    options = config.get("options_config") or {}
    risk_free = float(options.get("risk_free_rate", 0.05))
    multiplier = float(options.get("contract_multiplier", 1))
    commission = float(config.get("commission", 0.001))
    initial_cash = float(config.get("initial_cash", 1_000_000))
    cash = initial_cash
    positions: list[OptionPosition] = []
    trades: list[dict[str, Any]] = []
    equity_rows: list[dict[str, Any]] = []
    greek_rows: list[dict[str, Any]] = []
    volatility = {code: historical_volatility(frame["close"]) for code, frame in data_map.items()}
    dates = sorted(set().union(*(frame.index for frame in data_map.values())))

    for raw_timestamp in dates:
        timestamp = pd.Timestamp(raw_timestamp)
        date = str(timestamp.date())
        spots = {
            code: float(frame.loc[:timestamp, "close"].iloc[-1])
            for code, frame in data_map.items()
            if len(frame.loc[:timestamp])
        }
        ivs = {code: float(volatility[code].loc[:timestamp].iloc[-1]) for code in spots}
        for position in list(positions):
            if timestamp < position.expiry:
                continue
            settlement = position.intrinsic(spots[position.underlying])
            cash += settlement * position.quantity * multiplier
            _record_trade(
                trades, date, position, "exercise" if settlement else "expire", settlement
            )
            positions.remove(position)

        for instruction in by_date.get(date, []):
            action = instruction.get("action")
            underlying = str(instruction.get("underlying") or codes[0])
            for leg in instruction.get("legs") or []:
                option_type = str(leg.get("type", "call"))
                strike = float(leg.get("strike", spots[underlying]))
                expiry = pd.Timestamp(leg["expiry"])
                quantity = int(leg.get("qty", 1))
                price = bs_price(
                    spots[underlying],
                    strike,
                    max((expiry - timestamp).days / 365, 1 / 365),
                    risk_free,
                    ivs[underlying],
                    option_type,
                )
                if action == "open":
                    premium = price * abs(quantity) * multiplier
                    cash += (
                        premium * (1 - commission) if quantity < 0 else -premium * (1 + commission)
                    )
                    position = OptionPosition(
                        option_type, strike, expiry, quantity, price, date, underlying
                    )
                    positions.append(position)
                    _record_trade(trades, date, position, "sell" if quantity < 0 else "buy", price)
                elif action == "close":
                    position = next(
                        (
                            item
                            for item in positions
                            if item.underlying == underlying
                            and item.option_type == option_type
                            and item.strike == strike
                            and item.expiry == expiry
                        ),
                        None,
                    )
                    if position is not None:
                        premium = price * abs(position.quantity) * multiplier
                        cash += (
                            premium * (1 - commission)
                            if position.quantity > 0
                            else -premium * (1 + commission)
                        )
                        _record_trade(trades, date, position, "close", price)
                        positions.remove(position)

        equity = cash
        totals = {"delta": 0.0, "gamma": 0.0, "theta": 0.0, "vega": 0.0}
        for position in positions:
            spot = spots[position.underlying]
            years = position.years_left(timestamp)
            mark = bs_price(
                spot,
                position.strike,
                years,
                risk_free,
                ivs[position.underlying],
                position.option_type,
            )
            equity += mark * position.quantity * multiplier
            greeks = bs_greeks(
                spot,
                position.strike,
                years,
                risk_free,
                ivs[position.underlying],
                position.option_type,
            )
            for name in totals:
                totals[name] += greeks[name] * position.quantity * multiplier
        equity_rows.append(
            {"timestamp": date, "equity": equity, "cash": cash, "positions_value": equity - cash}
        )
        greek_rows.append({"timestamp": date, **totals, "num_positions": len(positions)})

    equity_series = pd.Series(
        [row["equity"] for row in equity_rows],
        index=pd.to_datetime([row["timestamp"] for row in equity_rows]),
    )
    returns = equity_series.pct_change().dropna()
    total_return = equity_series.iloc[-1] / initial_cash - 1
    annual_return = (1 + total_return) ** (bars_per_year / max(len(equity_series), 1)) - 1
    sharpe = (
        float(returns.mean() / returns.std(ddof=1) * math.sqrt(bars_per_year))
        if len(returns) > 1 and returns.std(ddof=1) > 0
        else 0.0
    )
    drawdown = equity_series / equity_series.cummax() - 1
    metrics = {
        "total_return": float(total_return),
        "annual_return": float(annual_return),
        "sharpe_ratio": sharpe,
        "max_drawdown": float(drawdown.min()),
        "trade_count": len(trades),
    }
    output = run_dir / "artifacts"
    output.mkdir(parents=True, exist_ok=True)
    for code, frame in data_map.items():
        frame.to_csv(output / f"ohlcv_{code}.csv")
    pd.DataFrame(equity_rows).to_csv(output / "equity.csv", index=False)
    pd.DataFrame(trades).to_csv(output / "trades.csv", index=False)
    pd.DataFrame(greek_rows).to_csv(output / "greeks.csv", index=False)
    pd.DataFrame([metrics]).to_csv(output / "metrics.csv", index=False)
    validation = run_validation(config, equity_series, seed=int(config.get("seed", 0)))
    if validation:
        from codex_trading.artifacts.json_io import write_strict_json

        write_strict_json(output / "validation.json", validation)
    write_run_card(
        run_dir,
        config,
        metrics,
        data_sources=[str(getattr(loader, "name", config.get("source", "")))],
        strategy_path=run_dir / "code" / "signal_engine.py",
    )
    return metrics


def _record_trade(
    records: list[dict[str, Any]],
    timestamp: str,
    position: OptionPosition,
    side: str,
    price: float,
) -> None:
    records.append(
        {
            "timestamp": timestamp,
            "code": position.underlying,
            "option_type": position.option_type,
            "strike": position.strike,
            "expiry": str(position.expiry.date()),
            "side": side,
            "price": price,
            "qty": position.quantity,
            "pnl": (price - position.entry_price) * position.quantity,
            "entry_date": position.entry_date,
        }
    )
