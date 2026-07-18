from __future__ import annotations

import logging
from typing import Any

from codex_trading.market_data.loaders.base import NoAvailableSourceError

logger = logging.getLogger(__name__)

LOADER_REGISTRY: dict[str, type[Any]] = {}

VALID_SOURCES = {
    "tushare",
    "okx",
    "yfinance",
    "akshare",
    "baostock",
    "tencent",
    "mootdx",
    "ccxt",
    "futu",
    "eastmoney",
    "sina",
    "stooq",
    "yahoo",
    "finnhub",
    "alphavantage",
    "tiingo",
    "fmp",
    "qveris",
    "india_broker",
    "longbridge",
    "local",
    "auto",
}

FALLBACK_CHAINS = {
    "a_share": ["tencent", "mootdx", "eastmoney", "baostock", "akshare", "tushare", "local"],
    "us_equity": [
        "yahoo",
        "stooq",
        "sina",
        "eastmoney",
        "yfinance",
        "tiingo",
        "fmp",
        "finnhub",
        "alphavantage",
        "longbridge",
        "akshare",
        "local",
    ],
    "hk_equity": ["eastmoney", "yahoo", "futu", "yfinance", "akshare", "longbridge", "local"],
    "india_equity": ["yahoo", "yfinance", "india_broker", "local"],
    "crypto": ["okx", "ccxt", "yfinance", "local"],
    "futures": ["tushare", "akshare", "local"],
    "fund": ["tushare", "akshare", "local"],
    "macro": ["akshare", "tushare", "local"],
    "forex": ["akshare", "yfinance", "local"],
}

_NO_NETWORK_FALLBACK_SOURCES = frozenset({"local", "qveris"})


def register(cls: type[Any]) -> type[Any]:
    LOADER_REGISTRY[cls.name] = cls
    return cls


def _ensure_registered() -> None:
    from codex_trading.market_data.loaders import local, okx, tencent, yahoo  # noqa: F401


def resolve_loader(market: str) -> Any:
    _ensure_registered()
    chain = FALLBACK_CHAINS.get(market, [])
    tried: list[str] = []
    for name in chain:
        loader_cls = LOADER_REGISTRY.get(name)
        if loader_cls is None:
            continue
        tried.append(name)
        try:
            loader = loader_cls()
        except Exception as exc:
            logger.debug("loader %s failed to construct: %s", name, exc)
            continue
        if loader.is_available():
            return loader
    raise NoAvailableSourceError(
        f"No available data source for market '{market}'. "
        f"Tried: {tried or chain}. Check network and API token config."
    )


def get_loader_cls_with_fallback(source: str) -> type[Any]:
    _ensure_registered()
    loader_cls = LOADER_REGISTRY.get(source)
    if loader_cls is None:
        raise NoAvailableSourceError(f"Unknown data source: {source}")
    try:
        instance = loader_cls()
    except Exception as exc:
        logger.debug("loader %s failed to construct: %s", source, exc)
        instance = None
    if instance is not None and instance.is_available():
        return loader_cls
    if source in _NO_NETWORK_FALLBACK_SOURCES:
        raise NoAvailableSourceError(
            f"Data source '{source}' is unavailable and does not fall back to a "
            "network source. Check your local Data Bridge config "
            "(~/.codex-trading/data-bridge/config.yaml)."
        )
    for market in loader_cls.markets:
        try:
            return type(resolve_loader(market))
        except NoAvailableSourceError:
            continue
    raise NoAvailableSourceError(f"Data source '{source}' is unavailable and no fallback found.")
