from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from codex_trading.market_data.service import (
    DEFAULT_MAX_ROWS,
    _json_safe,
    cap_rows,
    detect_source,
    fetch_market_data,
    fetch_market_data_json,
)


@pytest.mark.parametrize(
    "code,expected",
    [
        ("600519.SH", "tencent"),
        ("000001.SZ", "tencent"),
        ("430139.BJ", "tencent"),
        ("AAPL.US", "yahoo"),
        ("700.HK", "yahoo"),
        ("RELIANCE.NS", "yahoo"),
        ("M&M.NS", "yahoo"),
        ("500325.BO", "yahoo"),
        ("BTC-USDT", "okx"),
        ("ETH/USDT", "ccxt"),
        ("local:my_file", "local"),
        ("something_weird", "tushare"),
    ],
)
def test_detect_source_matches_baseline(code: str, expected: str) -> None:
    assert detect_source(code) == expected


def test_row_cap_matches_baseline_stride_and_pins_last() -> None:
    rows = [{"a": index} for index in range(10)]
    result = cap_rows(rows, 4)
    assert isinstance(result, dict)
    assert result["data"] == [{"a": 0}, {"a": 3}, {"a": 6}, {"a": 9}]
    assert result["rows"] == 10
    assert result["returned"] == 4

    long_rows = [{"a": index} for index in range(DEFAULT_MAX_ROWS + 10)]
    assert cap_rows(long_rows, -1)["truncated"] is True


def test_json_safe_matches_baseline() -> None:
    assert _json_safe(float("nan")) is None
    assert _json_safe(float("inf")) is None
    assert _json_safe(np.int64(5)) == 5
    assert _json_safe(pd.Timestamp("2026-01-01")) == "2026-01-01T00:00:00"


class _StubLoader:
    def fetch(self, codes, start_date, end_date, interval="1D"):
        index = pd.to_datetime(["2026-01-01", "2026-01-02"])
        index.name = "trade_date"
        return {
            code: pd.DataFrame({"close": [1.0, 2.0], "volume": [100, 200]}, index=index)
            for code in codes
        }


class _PartialLoader:
    def fetch(self, codes, start_date, end_date, interval="1D"):
        index = pd.to_datetime(["2026-01-01"])
        index.name = "trade_date"
        return {codes[0]: pd.DataFrame({"close": [1.0]}, index=index)}


class _LocalAliasLoader:
    def fetch(self, codes, start_date, end_date, interval="1D"):
        index = pd.to_datetime(["2026-01-01"])
        index.name = "trade_date"
        return {codes[0].split(":", 1)[-1]: pd.DataFrame({"close": [1.0]}, index=index)}


def test_fetch_groups_normalizes_and_reports_unresolved() -> None:
    seen: list[str] = []

    def resolver(source: str):
        seen.append(source)
        return _StubLoader

    result = fetch_market_data(
        codes=["AAPL.US", "BTC-USDT"],
        start_date="2026-01-01",
        end_date="2026-01-02",
        loader_resolver=resolver,
    )
    assert set(seen) == {"yahoo", "okx"}
    assert result["AAPL.US"][0]["trade_date"] == "2026-01-01T00:00:00"

    partial = fetch_market_data(
        codes=["A.US", "B.US"],
        start_date="2026-01-01",
        end_date="2026-01-02",
        source="yahoo",
        loader_resolver=lambda source: _PartialLoader,
    )
    assert partial["_unresolved"] == ["B.US"]


def test_local_alias_and_strict_json_match_baseline() -> None:
    result = fetch_market_data(
        codes=["local:AAPL.US"],
        start_date="2026-01-01",
        end_date="2026-01-02",
        loader_resolver=lambda source: _LocalAliasLoader,
    )
    assert "_unresolved" not in result
    assert "AAPL.US" in result

    payload = fetch_market_data_json(
        codes=["AAPL.US"],
        start_date="2026-01-01",
        end_date="2026-01-02",
        source="yahoo",
        loader_resolver=lambda source: _StubLoader,
    )
    assert "AAPL.US" in json.loads(payload)
