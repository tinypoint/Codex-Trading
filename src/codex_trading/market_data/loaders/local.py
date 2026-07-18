from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from codex_trading.market_data.loaders.base import (
    cached_loader_fetch,
    validate_date_range,
    validate_ohlc,
)
from codex_trading.market_data.loaders.registry import register

logger = logging.getLogger(__name__)

_CONFIG_PATH = Path.home() / ".codex-trading" / "data-bridge" / "config.yaml"
_DEFAULT_COLUMNS = {
    "date": "date",
    "open": "open",
    "high": "high",
    "low": "low",
    "close": "close",
    "volume": "volume",
}
_RESAMPLE_RULES = {
    "1m": "1min",
    "5m": "5min",
    "15m": "15min",
    "30m": "30min",
    "1H": "1h",
    "4H": "4h",
    "1D": "1D",
}
_OHLCV_AGG = {
    "open": "first",
    "high": "max",
    "low": "min",
    "close": "last",
    "volume": "sum",
}


def _resample_to_interval(
    frame: pd.DataFrame,
    interval: str,
    symbol: str,
) -> pd.DataFrame:
    rule = _RESAMPLE_RULES.get(interval)
    if frame.empty:
        return frame
    if rule is None:
        logger.warning(
            "local loader: unsupported interval %r for %s; returning source bars",
            interval,
            symbol,
        )
        return frame
    target = pd.Timedelta(rule)
    if len(frame.index) >= 2:
        source = frame.index.to_series().diff().dropna().median()
        if pd.notna(source):
            if target < source:
                logger.warning(
                    "local loader: cannot upsample %s source bars to %s for %s; "
                    "returning source bars",
                    source,
                    interval,
                    symbol,
                )
                return frame
            if target == source:
                return frame
    result = frame.resample(rule).agg(_OHLCV_AGG)
    result = result.dropna(subset=["open", "high", "low", "close"])
    result.index.name = frame.index.name
    return result


def _load_config() -> dict[str, Any] | None:
    if not _CONFIG_PATH.exists():
        return None
    with _CONFIG_PATH.open("r", encoding="utf-8") as config_file:
        return yaml.safe_load(config_file) or {}


def _normalize_columns(
    frame: pd.DataFrame,
    column_map: dict[str, str],
    date_format: str | None,
) -> pd.DataFrame | None:
    rename = {
        source: standard
        for standard, source in column_map.items()
        if standard != "date" and source in frame.columns
    }
    frame = frame.rename(columns=rename)
    if not {"open", "high", "low", "close"}.issubset(frame.columns):
        return None
    date_column = column_map.get("date", "date")
    if date_column not in frame.columns:
        return None
    parsed = pd.to_datetime(
        frame[date_column],
        format=date_format,
        errors="coerce",
        utc=True,
    )
    frame["trade_date"] = parsed.dt.tz_convert(None)
    frame = frame.dropna(subset=["trade_date"]).set_index("trade_date").sort_index()
    columns = ["open", "high", "low", "close"]
    if "volume" in frame.columns:
        columns.append("volume")
    frame = frame[columns]
    for column in columns:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=["open", "high", "low", "close"])
    frame = validate_ohlc(frame)
    for column in columns:
        frame[column] = frame[column].astype("float64")
    if "volume" not in frame.columns:
        frame["volume"] = 0.0
    return frame


def _read_csv(
    path: str,
    column_map: dict[str, str],
    date_format: str | None,
) -> pd.DataFrame | None:
    return _normalize_columns(pd.read_csv(path), column_map, date_format)


def _read_parquet(
    path: str,
    column_map: dict[str, str],
    date_format: str | None,
) -> pd.DataFrame | None:
    frame = pd.read_parquet(path)
    if isinstance(frame.index, pd.DatetimeIndex):
        frame = frame.reset_index()
        if date_format is None and column_map.get("date", "date") not in frame.columns:
            column_map = dict(column_map)
            column_map["date"] = frame.columns[0]
    return _normalize_columns(frame, column_map, date_format)


def _read_duckdb(
    path: str,
    query: str,
    column_map: dict[str, str],
    date_format: str | None,
) -> pd.DataFrame | None:
    import duckdb

    with duckdb.connect(path, read_only=True) as connection:
        frame = connection.execute(query).df()
    return _normalize_columns(frame, column_map, date_format)


@register
class LocalLoader:
    name = "local"
    markets = {
        "us_equity",
        "a_share",
        "hk_equity",
        "crypto",
        "futures",
        "forex",
        "macro",
        "fund",
    }
    requires_auth = False

    def __init__(self) -> None:
        self._config: dict[str, Any] | None = None
        self._source_by_symbol: dict[str, dict[str, Any]] = {}

    def is_available(self) -> bool:
        config = _load_config()
        return bool(config and isinstance(config.get("sources"), list) and config["sources"])

    def _ensure_config(self) -> None:
        if self._config is not None:
            return
        self._config = _load_config() or {}
        self._source_by_symbol = {}
        for entry in self._config.get("sources", []):
            symbol = entry.get("symbol", "").strip()
            if symbol:
                self._source_by_symbol[symbol] = entry

    def fetch(
        self,
        codes: list[str],
        start_date: str,
        end_date: str,
        *,
        interval: str = "1D",
        fields: list[str] | None = None,
    ) -> dict[str, pd.DataFrame]:
        del fields
        validate_date_range(start_date, end_date)
        self._ensure_config()
        result: dict[str, pd.DataFrame] = {}
        for code in codes:
            clean = code.split(":", 1)[1] if code.startswith("local:") else code
            if clean not in self._source_by_symbol:
                logger.warning("local loader: no config entry for symbol %s", clean)
                continue
            try:
                frame = cached_loader_fetch(
                    source=self.name,
                    symbol=clean,
                    timeframe=interval,
                    start_date=start_date,
                    end_date=end_date,
                    fields=None,
                    fetch=lambda symbol=clean: self._fetch_one(
                        symbol,
                        start_date,
                        end_date,
                        interval,
                    ),
                )
                if frame is not None and not frame.empty:
                    result[clean] = frame
            except Exception as exc:
                logger.warning("local loader failed for %s: %s", clean, exc)
        return result

    def _fetch_one(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        interval: str = "1D",
    ) -> pd.DataFrame | None:
        entry = self._source_by_symbol.get(symbol)
        if entry is None:
            return None
        source_type = entry.get("type", "csv").strip().lower()
        column_map = dict(_DEFAULT_COLUMNS)
        if isinstance(entry.get("columns"), dict):
            column_map.update(
                {key: value for key, value in entry["columns"].items() if isinstance(value, str)}
            )
        date_format = entry.get("date_format")
        if not isinstance(date_format, str) or not date_format.strip():
            date_format = None
        if source_type == "duckdb":
            database_path = str(Path(entry.get("db_path", "")).expanduser())
            query = entry.get("query", "").strip()
            if not database_path or not query:
                return None
            frame = _read_duckdb(database_path, query, column_map, date_format)
        else:
            readers = {"csv": _read_csv, "parquet": _read_parquet}
            reader = readers.get(source_type)
            path = entry.get("path", "").strip()
            if reader is None or not path:
                return None
            frame = reader(str(Path(path).expanduser()), column_map, date_format)
        if frame is None:
            return None
        start = pd.Timestamp(start_date)
        end = pd.Timestamp(end_date) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
        frame = frame[(frame.index >= start) & (frame.index <= end)]
        if frame.empty:
            return None
        result = _resample_to_interval(frame, interval, symbol)
        return result if not result.empty else None


# Baseline compatibility name used by legacy wrappers.
DataLoader = LocalLoader
