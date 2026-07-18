from __future__ import annotations

import pandas as pd
import pytest

from codex_trading.backtest.engines.options_portfolio import (
    bs_greeks,
    bs_price,
    run_options_backtest,
)


def test_black_scholes_reference_price_and_greeks():
    assert bs_price(100, 100, 1, 0.05, 0.2, "call") == pytest.approx(10.4506, abs=1e-4)
    greeks = bs_greeks(100, 100, 1, 0.05, 0.2, "call")
    assert greeks["delta"] == pytest.approx(0.6368, abs=1e-4)
    assert greeks["gamma"] > 0
    assert greeks["vega"] > 0


def test_options_portfolio_writes_equity_trades_greeks_and_run_card(tmp_path):
    dates = pd.date_range("2024-01-01", periods=5)
    frame = pd.DataFrame({"close": [100, 102, 104, 106, 108]}, index=dates)

    class Loader:
        name = "fixture"

        def fetch(self, *_args, **_kwargs):
            return {"TEST.US": frame}

    class Signals:
        def generate(self, _data_map):
            return [
                {
                    "date": "2024-01-01",
                    "action": "open",
                    "underlying": "TEST.US",
                    "legs": [{"type": "call", "strike": 100, "expiry": "2024-01-04", "qty": 1}],
                }
            ]

    config = {
        "engine": "options",
        "codes": ["TEST.US"],
        "initial_cash": 1_000,
        "options_config": {"risk_free_rate": 0.05, "contract_multiplier": 1},
    }
    metrics = run_options_backtest(config, Loader(), Signals(), tmp_path)

    assert metrics["trade_count"] == 2
    for relative in (
        "artifacts/equity.csv",
        "artifacts/trades.csv",
        "artifacts/greeks.csv",
        "artifacts/metrics.csv",
        "run_card.json",
    ):
        assert (tmp_path / relative).is_file()
    trades = pd.read_csv(tmp_path / "artifacts" / "trades.csv")
    assert trades["side"].tolist() == ["buy", "exercise"]
