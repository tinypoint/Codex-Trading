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
class OkxLoader:
    name = "okx"
    markets = {"crypto"}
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

    def _fetch_one(self, code, start, end, interval):
        payload = _get_json(
            "https://www.okx.com/api/v5/market/history-candles",
            {"instId": code, "bar": interval, "limit": 300},
        )
        rows = payload.get("data") or []
        if not rows:
            return None
        frame = pd.DataFrame(
            rows,
            columns=[
                "ts",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "vol_ccy",
                "vol_quote",
                "confirm",
            ],
        )
        frame["trade_date"] = pd.to_datetime(frame["ts"].astype("int64"), unit="ms")
        frame = frame.set_index("trade_date").sort_index()
        for column in ("open", "high", "low", "close", "volume"):
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        frame = frame.loc[pd.Timestamp(start) : pd.Timestamp(end)]
        return frame[["open", "high", "low", "close", "volume"]].dropna(
            subset=["open", "high", "low", "close"]
        )


DataLoader = OkxLoader
