from __future__ import annotations

import pandas as pd
import pytest

from codex_trading.backtest.engines.china_a import ChinaAEngine
from codex_trading.backtest.engines.crypto import CryptoEngine


def test_china_a_market_rules_and_fees_match_baseline() -> None:
    engine = ChinaAEngine({})
    bar = pd.Series({"close": 10.0, "pre_close": 10.0})

    assert engine.can_execute("000001.SZ", -1, bar) is False
    assert engine.round_size(599, 10) == 500
    assert engine.calc_commission(1000, 10, 1, True) == 5.1
    assert engine.calc_commission(1000, 10, 1, False) == 10.1
    assert engine.apply_slippage(10, 1) == pytest.approx(10.01)


def test_china_a_price_limits_match_baseline() -> None:
    engine = ChinaAEngine({})
    limit_up = pd.Series({"close": 11.0, "pre_close": 10.0})
    assert engine.can_execute("000001.SZ", 1, limit_up) is False

    star_limit = pd.Series({"close": 11.0, "pre_close": 10.0})
    assert engine.can_execute("688001.SH", 1, star_limit) is True


def test_crypto_market_rules_and_fees_match_baseline() -> None:
    engine = CryptoEngine({})
    bar = pd.Series({"close": 100.0})

    assert engine.can_execute("BTC-USDT", -1, bar) is True
    assert engine.round_size(1.12345678, 100) == 1.123457
    assert engine.calc_commission(2, 100, 1, True) == 0.1
    assert engine.calc_commission(2, 100, 1, False) == 0.04
    assert engine.apply_slippage(100, -1) == pytest.approx(99.95)
