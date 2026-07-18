from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
import yaml

import codex_trading.market_data.loaders.local as local_loader


def _configure(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, sources: list[dict]) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump({"sources": sources}), encoding="utf-8")
    monkeypatch.setattr(local_loader, "_CONFIG_PATH", config_path)


def test_local_csv_prefix_and_column_mapping_match_baseline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    csv_path = tmp_path / "aapl.csv"
    csv_path.write_text(
        "Date,Open,High,Low,Close,Volume\n"
        "2026-01-01,10,11,9,10.5,1000\n"
        "2026-01-02,12,13,11,12.5,1500\n",
        encoding="utf-8",
    )
    _configure(
        monkeypatch,
        tmp_path,
        [
            {
                "symbol": "AAPL.US",
                "type": "csv",
                "path": str(csv_path),
                "columns": {
                    "date": "Date",
                    "open": "Open",
                    "high": "High",
                    "low": "Low",
                    "close": "Close",
                    "volume": "Volume",
                },
            }
        ],
    )

    frames = local_loader.LocalLoader().fetch(["local:AAPL.US"], "2026-01-01", "2026-01-02")
    assert list(frames["AAPL.US"]["close"]) == [10.5, 12.5]
    assert frames["AAPL.US"].dtypes["close"] == "float64"


def test_local_intraday_resampling_matches_baseline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    csv_path = tmp_path / "bars.csv"
    rows = ["Date,Open,High,Low,Close,Volume"]
    for hour in range(8):
        rows.append(
            f"2026-01-01 {hour:02d}:00:00,{10 + hour},{12 + hour},"
            f"{9 + hour},{11 + hour},{100 + 10 * hour}"
        )
    csv_path.write_text("\n".join(rows), encoding="utf-8")
    _configure(
        monkeypatch,
        tmp_path,
        [
            {
                "symbol": "AAA.US",
                "type": "csv",
                "path": str(csv_path),
                "columns": {
                    "date": "Date",
                    "open": "Open",
                    "high": "High",
                    "low": "Low",
                    "close": "Close",
                    "volume": "Volume",
                },
            }
        ],
    )

    frame = local_loader.LocalLoader().fetch(["AAA.US"], "2026-01-01", "2026-01-01", interval="4H")[
        "AAA.US"
    ]
    assert len(frame) == 2
    assert frame.iloc[0].to_dict() == {
        "open": 10.0,
        "high": 15.0,
        "low": 9.0,
        "close": 14.0,
        "volume": 460.0,
    }


def test_timezone_offsets_normalize_to_naive_utc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    csv_path = tmp_path / "dst.csv"
    csv_path.write_text(
        "Date,Open,High,Low,Close,Volume\n"
        "2026-01-15T09:30:00-05:00,10,11,9,10.5,1000\n"
        "2026-07-15T09:30:00-04:00,12,13,11,12.5,1500\n",
        encoding="utf-8",
    )
    _configure(
        monkeypatch,
        tmp_path,
        [
            {
                "symbol": "DST.US",
                "type": "csv",
                "path": str(csv_path),
                "columns": {
                    "date": "Date",
                    "open": "Open",
                    "high": "High",
                    "low": "Low",
                    "close": "Close",
                    "volume": "Volume",
                },
            }
        ],
    )
    frame = local_loader.LocalLoader().fetch(["local:DST.US"], "2026-01-01", "2026-07-31")["DST.US"]
    assert frame.index.tz is None
    assert list(frame.index) == [
        pd.Timestamp("2026-01-15 14:30:00"),
        pd.Timestamp("2026-07-15 13:30:00"),
    ]
