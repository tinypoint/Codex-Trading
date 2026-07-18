from __future__ import annotations

import time

import pandas as pd
import pytest

from codex_trading.market_data.loaders.base import (
    cached_loader_fetch,
    retry_with_budget,
)


def test_retry_only_retries_declared_transient() -> None:
    calls = 0

    def flaky() -> int:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise ConnectionError("temporary")
        return 7

    assert (
        retry_with_budget(
            flaky,
            transient=ConnectionError,
            deadline=time.monotonic() + 1,
            label="test",
            max_retries=2,
            backoff=(0, 0),
        )
        == 7
    )
    assert calls == 3

    with pytest.raises(ValueError):
        retry_with_budget(
            lambda: (_ for _ in ()).throw(ValueError("permanent")),
            transient=ConnectionError,
            deadline=time.monotonic() + 1,
            label="test",
            backoff=(0, 0, 0),
        )


def test_cache_avoids_second_fetch(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CODEX_TRADING_DATA_CACHE", "1")
    monkeypatch.setenv("CODEX_TRADING_DATA_CACHE_ROOT", str(tmp_path))
    calls = 0

    def fetch() -> pd.DataFrame:
        nonlocal calls
        calls += 1
        return pd.DataFrame(
            {"close": [1.0]},
            index=pd.to_datetime(["2026-01-01"]),
        )

    kwargs = {
        "source": "test",
        "symbol": "A",
        "timeframe": "1D",
        "start_date": "2026-01-01",
        "end_date": "2026-01-01",
        "fields": None,
        "fetch": fetch,
    }
    first = cached_loader_fetch(**kwargs)
    second = cached_loader_fetch(**kwargs)
    assert calls == 1
    assert first is not None and second is not None
    pd.testing.assert_frame_equal(first, second, check_freq=False)
