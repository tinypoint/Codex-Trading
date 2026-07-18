from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from codex_trading.backtest.runner import run_backtest_directory


def _write_run(run_dir: Path) -> None:
    data_path = run_dir / "data.csv"
    data_path.write_text(
        "date,open,high,low,close,volume\n"
        "2026-01-01,10,10.5,9.5,10,1000\n"
        "2026-01-02,11,11.5,10.5,11,1000\n"
        "2026-01-03,12,12.5,11.5,12,1000\n"
        "2026-01-04,13,13.5,12.5,13,1000\n",
        encoding="utf-8",
    )
    (run_dir / "config.json").write_text(
        json.dumps(
            {
                "source": "local",
                "codes": ["AAPL.US"],
                "start_date": "2026-01-01",
                "end_date": "2026-01-04",
                "initial_cash": 1000,
                "slippage_us": 0.0,
                "data_bridge": {
                    "sources": [
                        {
                            "symbol": "AAPL.US",
                            "type": "csv",
                            "path": str(data_path),
                        }
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    code_dir = run_dir / "code"
    code_dir.mkdir()
    (code_dir / "signal_engine.py").write_text(
        "import pandas as pd\n\n"
        "class SignalEngine:\n"
        "    def generate(self, data_map):\n"
        "        return {\n"
        "            code: pd.Series([1.0, 1.0, 0.0, 0.0], index=frame.index)\n"
        "            for code, frame in data_map.items()\n"
        "        }\n",
        encoding="utf-8",
    )


def test_local_signal_engine_backtest_writes_baseline_artifacts(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    _write_run(run_dir)

    metrics = run_backtest_directory(run_dir)

    artifacts = run_dir / "artifacts"
    assert metrics["trade_count"] == 1
    assert metrics["total_return"] == pytest.approx(2 / 11, abs=1e-4)
    assert {
        "metrics.csv",
        "equity.csv",
        "trades.csv",
        "positions.csv",
        "ohlcv_AAPL.US.csv",
    }.issubset(path.name for path in artifacts.iterdir())

    trades = pd.read_csv(artifacts / "trades.csv")
    assert list(trades["timestamp"]) == ["2026-01-02", "2026-01-04"]
    assert list(trades["side"]) == ["buy", "sell"]
    assert list(trades["reason"]) == ["signal", "signal"]

    equity = pd.read_csv(artifacts / "equity.csv")
    assert list(equity.columns[:4]) == ["timestamp", "ret", "equity", "drawdown"]
    assert not equity["equity"].isna().any()


def test_signal_contract_rejects_non_series(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    _write_run(run_dir)
    (run_dir / "code" / "signal_engine.py").write_text(
        "class SignalEngine:\n"
        "    def generate(self, data_map):\n"
        "        return {'AAPL.US': [1, 0]}\n",
        encoding="utf-8",
    )

    try:
        run_backtest_directory(run_dir)
    except TypeError as exc:
        assert "expected pandas Series" in str(exc)
    else:
        raise AssertionError("invalid SignalEngine output was accepted")


def test_generated_signal_engine_cannot_read_files(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    _write_run(run_dir)
    (run_dir / "code" / "signal_engine.py").write_text(
        "open('/etc/passwd').read()\n"
        "class SignalEngine:\n"
        "    def generate(self, data_map):\n"
        "        return {}\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="forbidden builtin: open"):
        run_backtest_directory(run_dir)


def test_generated_signal_engine_imports_are_allowlisted(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    _write_run(run_dir)
    (run_dir / "code" / "signal_engine.py").write_text(
        "import http.client\nclass SignalEngine:\n    pass\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="unsupported module: http"):
        run_backtest_directory(run_dir)


def test_isolated_worker_is_terminated_on_timeout(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    _write_run(run_dir)
    (run_dir / "code" / "signal_engine.py").write_text(
        "class SignalEngine:\n"
        "    def generate(self, data_map):\n"
        "        while True:\n"
        "            pass\n",
        encoding="utf-8",
    )

    with pytest.raises(TimeoutError, match="execution limit"):
        run_backtest_directory(run_dir, timeout=0.5)
