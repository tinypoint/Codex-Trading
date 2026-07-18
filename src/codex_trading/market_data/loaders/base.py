from __future__ import annotations

import hashlib
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol, runtime_checkable

import pandas as pd


class NoAvailableSourceError(Exception):
    """Raised when no data source is available for a market."""


@runtime_checkable
class Loader(Protocol):
    name: str
    markets: set[str]
    requires_auth: bool

    def is_available(self) -> bool: ...

    def fetch(
        self,
        codes: list[str],
        start_date: str,
        end_date: str,
        *,
        interval: str = "1D",
        fields: list[str] | None = None,
    ) -> dict[str, pd.DataFrame]: ...


def validate_date_range(start_date: str, end_date: str) -> None:
    try:
        start = pd.Timestamp(start_date)
        end = pd.Timestamp(end_date)
    except Exception as exc:
        raise ValueError(f"Invalid date format: start={start_date!r}, end={end_date!r}") from exc
    if start > end:
        raise ValueError(f"start_date ({start_date}) > end_date ({end_date})")


def validate_ohlc(frame: pd.DataFrame, *, strategy: str = "drop") -> pd.DataFrame:
    required = ("open", "high", "low", "close")
    if frame.empty or not all(column in frame.columns for column in required):
        return frame
    open_, high, low, close = (frame[column] for column in required)
    invalid = (
        (high < low)
        | (high < open_)
        | (high < close)
        | (low > open_)
        | (low > close)
        | (open_ <= 0)
        | (high <= 0)
        | (low <= 0)
        | (close <= 0)
    )
    count = int(invalid.sum())
    if count == 0:
        return frame
    if strategy == "raise":
        raise ValueError(f"{count} bar(s) violate OHLC invariants")
    if strategy == "warn":
        return frame
    return frame[~invalid]


def retry_with_budget[T](
    function: Callable[[], T],
    *,
    transient: type[BaseException] | tuple[type[BaseException], ...],
    deadline: float,
    label: str,
    max_retries: int = 3,
    backoff: tuple[float, ...] = (0.5, 1.5, 4.0),
) -> T:
    if len(backoff) < max_retries:
        raise ValueError("backoff must cover max_retries")
    for attempt in range(max_retries + 1):
        try:
            return function()
        except transient as exc:
            remaining = deadline - time.monotonic()
            if attempt == max_retries or remaining <= 0:
                raise TimeoutError(f"{label} failed after {attempt + 1} attempt(s): {exc}") from exc
            time.sleep(min(backoff[attempt], max(0.0, remaining)))
    raise AssertionError("unreachable")


def cached_loader_fetch(
    *,
    source: str,
    symbol: str,
    timeframe: str,
    start_date: str,
    end_date: str,
    fields: list[str] | None,
    fetch: Callable[[], pd.DataFrame | None],
) -> pd.DataFrame | None:
    """Opt-in, content-addressed CSV cache around one loader fetch."""
    enabled = os.getenv("CODEX_TRADING_DATA_CACHE", "").lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    if not enabled:
        return fetch()
    root = Path(
        os.getenv(
            "CODEX_TRADING_DATA_CACHE_ROOT",
            str(Path.home() / ".codex-trading" / "cache" / "loaders"),
        )
    ).expanduser()
    payload = "\0".join([source, symbol, timeframe, start_date, end_date, ",".join(fields or [])])
    target = root / source / f"{hashlib.sha256(payload.encode()).hexdigest()}.csv"
    if target.is_file():
        return pd.read_csv(target, index_col=0, parse_dates=True)
    frame = fetch()
    if frame is not None and not frame.empty:
        target.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(target)
    return frame
