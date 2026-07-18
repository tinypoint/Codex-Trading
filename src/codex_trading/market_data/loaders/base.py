from __future__ import annotations

from collections.abc import Callable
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


def cached_loader_fetch[T](*, fetch: Callable[[], T], **_: object) -> T:
    """Compatibility boundary; cache implementation is migrated separately."""
    return fetch()
