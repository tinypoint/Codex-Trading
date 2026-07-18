import codex_trading.market_data.loaders.tencent as tencent
from codex_trading.market_data.loaders.tencent import TencentLoader


def test_tencent_normalizes_rows(monkeypatch):
    monkeypatch.setattr(
        TencentLoader,
        "fetch_rows",
        lambda *args: [
            {
                "date": "2026-01-01",
                "open": 1.0,
                "high": 2.0,
                "low": 0.5,
                "close": 1.5,
                "volume": 10.0,
            }
        ],
    )
    result = TencentLoader().fetch(["000001.SZ"], "2026-01-01", "2026-01-01")
    assert result["000001.SZ"].iloc[0]["close"] == 1.5


def test_tencent_http_payload(monkeypatch):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self):
            return b'{"data":{"sz000001":{"qfqday":[["2026-01-01","1","1.5","2","0.5","10"]]}}}'

    monkeypatch.setattr(tencent, "urlopen", lambda *args, **kwargs: Response())
    rows = TencentLoader().fetch_rows("000001.SZ", "2026-01-01", "2026-01-01", "1D")
    assert rows[0]["close"] == 1.5
