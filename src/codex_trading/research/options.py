from __future__ import annotations

import json
import math

from codex_trading.backtest.engines.options_portfolio import bs_greeks, bs_price


def analyze_options(
    spot: float,
    strike: float,
    expiry_days: float,
    risk_free_rate: float = 0.03,
    volatility: float = 0.25,
    option_type: str = "call",
) -> str:
    """Price a European option and return Black-Scholes Greeks."""
    try:
        values = (spot, strike, expiry_days, risk_free_rate, volatility)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("all numeric inputs must be finite")
        if spot <= 0 or strike <= 0:
            raise ValueError("spot and strike must be positive")
        if expiry_days < 0:
            raise ValueError("expiry_days must be non-negative")
        if volatility <= 0:
            raise ValueError("volatility must be positive")
        if option_type not in {"call", "put"}:
            raise ValueError("option_type must be 'call' or 'put'")

        years = expiry_days / 365
        price = bs_price(spot, strike, years, risk_free_rate, volatility, option_type)
        greeks = bs_greeks(spot, strike, years, risk_free_rate, volatility, option_type)
        payload: dict[str, object] = {
            "inputs": {
                "spot": spot,
                "strike": strike,
                "expiry_days": expiry_days,
                "risk_free_rate": risk_free_rate,
                "volatility": volatility,
                "option_type": option_type,
                "T_years": round(years, 6),
            },
            "price": round(price, 6),
            "delta": round(greeks["delta"], 6),
            "gamma": round(greeks["gamma"], 6),
            "theta": round(greeks["theta"], 6),
            "vega": round(greeks["vega"], 6),
        }
        if expiry_days == 0:
            payload.update(
                status="degenerate",
                degenerate=True,
                warning="option at expiry (T=0): Greeks are singular; intrinsic value returned",
            )
        else:
            payload["status"] = "ok"
        return _json(payload)
    except (TypeError, ValueError) as exc:
        return _json({"status": "error", "error": str(exc)})


def _json(payload: dict[str, object]) -> str:
    return json.dumps(payload, ensure_ascii=False, allow_nan=False)
