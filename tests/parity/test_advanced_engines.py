from __future__ import annotations

import pandas as pd

from codex_trading.backtest.engines.china_futures import ChinaFuturesEngine
from codex_trading.backtest.engines.composite import CompositeEngine, detect_market
from codex_trading.backtest.engines.crypto import CryptoEngine
from codex_trading.backtest.engines.global_futures import GlobalFuturesEngine
from codex_trading.backtest.models import Position


def test_futures_multiplier_changes_pnl_margin_and_size():
    engine = ChinaFuturesEngine({"codes": ["IF2406.CFFEX"], "initial_cash": 1_000_000})

    assert engine.get_contract_multiplier("IF2406.CFFEX") == 300
    assert engine._calc_pnl("IF2406.CFFEX", 1, 2, 3_000, 3_010) == 6_000
    assert engine._calc_margin("IF2406.CFFEX", 1, 3_000, 10) == 90_000
    assert engine._calc_raw_size("IF2406.CFFEX", 900_000, 3_000) == 1


def test_global_futures_extracts_contract_multiplier():
    engine = GlobalFuturesEngine({})

    assert engine.get_contract_multiplier("ESZ4.CME") == 50
    assert engine.get_contract_multiplier("MGCZ4.COMEX") == 10


def test_composite_routes_each_symbol_to_its_market_rules():
    codes = ["000001.SZ", "BTC-USDT", "IF2406.CFFEX", "ESZ4.CME", "AAPL.US"]
    engine = CompositeEngine({"codes": codes}, codes)

    assert [detect_market(code) for code in codes] == [
        "china_a",
        "crypto",
        "china_futures",
        "global_futures",
        "equity",
    ]
    assert engine._leverage_for_symbol("IF2406.CFFEX") != engine._leverage_for_symbol("ESZ4.CME")
    engine._active_symbol = "000001.SZ"
    assert engine.round_size(199, 10) == 100


def test_crypto_applies_funding_once_per_slot():
    engine = CryptoEngine({"initial_cash": 1_000, "funding_rate": 0.001})
    timestamp = pd.Timestamp("2024-01-01 08:00:00")
    engine.positions["BTC-USDT"] = Position(
        symbol="BTC-USDT",
        direction=1,
        entry_price=100,
        entry_time=timestamp,
        size=1,
    )
    bar = pd.Series({"close": 100})

    engine.on_bar("BTC-USDT", bar, timestamp)
    engine.on_bar("BTC-USDT", bar, timestamp)

    assert engine.capital == 999.9


def test_crypto_liquidates_when_maintenance_exceeds_margin_equity():
    engine = CryptoEngine({"initial_cash": 1_000, "leverage": 10, "slippage": 0})
    timestamp = pd.Timestamp("2024-01-01 01:00:00")
    engine.positions["BTC-USDT"] = Position(
        symbol="BTC-USDT",
        direction=1,
        entry_price=100,
        entry_time=timestamp,
        size=10,
        leverage=10,
    )

    engine.on_bar("BTC-USDT", pd.Series({"close": 90}), timestamp)

    assert "BTC-USDT" not in engine.positions
    assert engine.trades[-1].exit_reason == "liquidation"
