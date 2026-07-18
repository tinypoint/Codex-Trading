import codex_trading.market_data.loaders.okx as okx
import codex_trading.market_data.loaders.yahoo as yahoo


def test_yahoo_payload_contract(monkeypatch):
    monkeypatch.setattr(
        yahoo,
        "_get_json",
        lambda *args: {
            "chart": {
                "result": [
                    {
                        "timestamp": [1767225600],
                        "indicators": {
                            "quote": [
                                {
                                    "open": [1],
                                    "high": [2],
                                    "low": [0.5],
                                    "close": [1.5],
                                    "volume": [10],
                                }
                            ]
                        },
                    }
                ]
            }
        },
    )
    result = yahoo.YahooLoader().fetch(["AAPL.US"], "2026-01-01", "2026-01-01")
    assert result["AAPL.US"].iloc[0]["close"] == 1.5


def test_okx_payload_contract(monkeypatch):
    monkeypatch.setattr(
        okx,
        "_get_json",
        lambda *args: {"data": [["1767225600000", "1", "2", ".5", "1.5", "10", "0", "0", "1"]]},
    )
    result = okx.OkxLoader().fetch(["BTC-USDT"], "2026-01-01", "2026-01-01")
    assert result["BTC-USDT"].iloc[0]["close"] == 1.5
