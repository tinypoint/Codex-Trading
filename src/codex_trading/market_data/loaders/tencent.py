from __future__ import annotations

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
        raise RuntimeError("Tencent HTTP transport unavailable")


DataLoader = TencentLoader
