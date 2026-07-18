from __future__ import annotations

import json
from urllib.parse import urlencode
from urllib.request import urlopen

import pandas as pd

from codex_trading.market_data.loaders.base import cached_loader_fetch, validate_date_range
from codex_trading.market_data.loaders.registry import register


def _get_json(url: str, params: dict[str, object]) -> dict:
    with urlopen(f"{url}?{urlencode(params)}", timeout=20) as response:  # noqa: S310
        return json.load(response)


@register
class YahooLoader:
    name = "yahoo"
    markets = {"us_equity", "hk_equity", "india_equity"}
    requires_auth = False

    def is_available(self) -> bool:
        return True

    def fetch(self, codes, start_date, end_date, *, interval="1D", fields=None):
        validate_date_range(start_date, end_date)
        result = {}
        for code in codes:
            frame = cached_loader_fetch(
                source=self.name,
                symbol=code,
                timeframe=interval,
                start_date=start_date,
                end_date=end_date,
                fields=fields,
                fetch=lambda code=code: self._fetch_one(code, start_date, end_date, interval),
            )
            if frame is not None and not frame.empty:
                result[code] = frame
        return result

    def _fetch_one(self, code: str, start: str, end: str, interval: str):
        symbol = code.removesuffix(".US")
        payload = _get_json(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
            {
                "period1": int(pd.Timestamp(start, tz="UTC").timestamp()),
                "period2": int((pd.Timestamp(end, tz="UTC") + pd.Timedelta(days=1)).timestamp()),
                "interval": {"1D": "1d", "1H": "1h"}.get(interval, "1d"),
            },
        )
        results = payload.get("chart", {}).get("result") or []
        if not results:
            return None
        item = results[0]
        quote = item.get("indicators", {}).get("quote", [{}])[0]
        frame = pd.DataFrame(
            quote,
            index=pd.to_datetime(item.get("timestamp", []), unit="s", utc=True).tz_convert(None),
        )
        frame.index.name = "trade_date"
        return frame[["open", "high", "low", "close", "volume"]].dropna(
            subset=["open", "high", "low", "close"]
        )


DataLoader = YahooLoader
