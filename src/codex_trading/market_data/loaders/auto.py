from __future__ import annotations

from collections import defaultdict

import pandas as pd

from codex_trading.market_data.loaders.registry import resolve_loader


class AutoLoader:
    """Route a mixed symbol list to the first available loader per market."""

    name = "auto"
    markets = {"a_share", "us_equity", "hk_equity", "crypto", "futures"}
    requires_auth = False

    def is_available(self) -> bool:
        return True

    def fetch(
        self,
        codes: list[str],
        start_date: str,
        end_date: str,
        *,
        interval: str = "1D",
        fields: list[str] | None = None,
    ) -> dict[str, pd.DataFrame]:
        grouped: dict[str, list[str]] = defaultdict(list)
        for code in codes:
            grouped[_market_for_symbol(code)].append(code)
        result: dict[str, pd.DataFrame] = {}
        for market, market_codes in grouped.items():
            loader = resolve_loader(market)
            result.update(
                loader.fetch(
                    market_codes,
                    start_date,
                    end_date,
                    interval=interval,
                    fields=fields,
                )
            )
        return result


def _market_for_symbol(code: str) -> str:
    upper = code.upper()
    if upper.endswith((".SZ", ".SH", ".BJ")):
        return "a_share"
    if upper.endswith(".HK"):
        return "hk_equity"
    if upper.endswith("-USDT") or "/USDT" in upper:
        return "crypto"
    if upper.endswith((".CFX", ".SHF", ".DCE", ".CZC", ".INE", ".CME", ".NYM")):
        return "futures"
    return "us_equity"
