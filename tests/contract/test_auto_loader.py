from __future__ import annotations

import pandas as pd

from codex_trading.market_data.loaders.auto import AutoLoader, _market_for_symbol


def test_auto_loader_symbol_market_routing() -> None:
    assert _market_for_symbol("600519.SH") == "a_share"
    assert _market_for_symbol("00700.HK") == "hk_equity"
    assert _market_for_symbol("AAPL") == "us_equity"
    assert _market_for_symbol("BTC-USDT") == "crypto"
    assert _market_for_symbol("ES.CME") == "futures"


def test_auto_loader_groups_mixed_symbols(monkeypatch) -> None:
    calls: list[tuple[str, tuple[str, ...]]] = []

    class FixtureLoader:
        def __init__(self, market: str) -> None:
            self.market = market

        def fetch(self, codes, *_args, **_kwargs):
            calls.append((self.market, tuple(codes)))
            return {
                code: pd.DataFrame(
                    {"open": [1.0], "high": [1.0], "low": [1.0], "close": [1.0]},
                    index=pd.to_datetime(["2026-01-01"]),
                )
                for code in codes
            }

    monkeypatch.setattr(
        "codex_trading.market_data.loaders.auto.resolve_loader",
        lambda market: FixtureLoader(market),
    )
    result = AutoLoader().fetch(
        ["600519.SH", "AAPL", "BTC-USDT"],
        "2026-01-01",
        "2026-01-02",
    )
    assert set(result) == {"600519.SH", "AAPL", "BTC-USDT"}
    assert calls == [
        ("a_share", ("600519.SH",)),
        ("us_equity", ("AAPL",)),
        ("crypto", ("BTC-USDT",)),
    ]
