from __future__ import annotations

import json
from urllib.parse import urlencode
from urllib.request import urlopen

import pandas as pd

from codex_trading.market_data.loaders.registry import register


@register
class TencentLoader:
    name = "tencent"
    markets = {"a_share"}
    requires_auth = False

    def is_available(self) -> bool:
        return True

    def fetch(self, codes, start_date, end_date, *, interval="1D", fields=None):
        """Tencent endpoint adapter; HTTP implementation is injected for testability."""
        result = {}
        for code in codes:
            rows = self.fetch_rows(code, start_date, end_date, interval)
            if rows:
                frame = pd.DataFrame(rows)
                frame["trade_date"] = pd.to_datetime(frame.pop("date"))
                frame = frame.set_index("trade_date").sort_index()
                result[code] = frame
        return result

    def fetch_rows(self, code, start_date, end_date, interval):
        if interval != "1D":
            raise ValueError("Tencent loader currently supports interval='1D'")
        raw, exchange = code.split(".", 1)
        symbol = f"{exchange.lower()}{raw}"
        params = {"param": f"{symbol},day,{start_date},{end_date},640,qfq"}
        url = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
        with urlopen(f"{url}?{urlencode(params)}", timeout=20) as response:  # noqa: S310
            payload = json.load(response)
        item = payload.get("data", {}).get(symbol, {})
        records = item.get("qfqday") or item.get("day") or []
        return [
            {
                "date": row[0],
                "open": float(row[1]),
                "close": float(row[2]),
                "high": float(row[3]),
                "low": float(row[4]),
                "volume": float(row[5]),
            }
            for row in records
            if len(row) >= 6
        ]


DataLoader = TencentLoader
