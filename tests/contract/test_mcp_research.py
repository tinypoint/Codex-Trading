from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from codex_trading.factors.report import run_factor_analysis
from codex_trading.mcp.server import mcp
from codex_trading.research.backtest import run_backtest
from codex_trading.research.options import analyze_options
from codex_trading.research.patterns import run_pattern

EXPECTED = {"backtest", "factor_analysis", "analyze_options", "pattern_recognition"}


@pytest.mark.anyio
async def test_mcp_research_tool_contracts() -> None:
    tools = await mcp.get_tools()
    assert set(tools) >= EXPECTED
    assert set(tools["backtest"].parameters["required"]) == {"run_dir"}
    assert set(tools["factor_analysis"].parameters["required"]) == {
        "factor_csv",
        "return_csv",
        "output_dir",
    }
    assert set(tools["analyze_options"].parameters["required"]) == {
        "spot",
        "strike",
        "expiry_days",
    }
    assert tools["analyze_options"].parameters["properties"]["risk_free_rate"]["default"] == 0.03
    assert set(tools["pattern_recognition"].parameters["properties"]) == {"run_dir"}


def test_factor_analysis_writes_baseline_artifacts(tmp_path: Path) -> None:
    dates = pd.date_range("2026-01-01", periods=3)
    columns = list("ABCDE")
    factors = pd.DataFrame(
        [[1, 2, 3, 4, 5], [5, 4, 3, 2, 1], [1, 2, 3, 4, 5]],
        index=dates,
        columns=columns,
    )
    returns = pd.DataFrame(
        [[0.01, 0.02, 0.03, 0.04, 0.05]] * 3,
        index=dates,
        columns=columns,
    )
    factor_csv = tmp_path / "factor.csv"
    return_csv = tmp_path / "return.csv"
    factors.to_csv(factor_csv)
    returns.to_csv(return_csv)

    payload = json.loads(
        run_factor_analysis(str(factor_csv), str(return_csv), str(tmp_path / "output"), 5)
    )

    assert payload["status"] == "ok"
    assert payload["ic_count"] == 3
    assert payload["files"] == ["ic_series.csv", "ic_summary.json", "group_equity.csv"]
    assert all((tmp_path / "output" / name).is_file() for name in payload["files"])


def test_options_analysis_returns_price_greeks_and_zero_expiry() -> None:
    payload = json.loads(analyze_options(100, 100, 365, 0.05, 0.2, "call"))
    assert payload["status"] == "ok"
    assert payload["price"] == pytest.approx(10.4506, abs=1e-4)
    assert set(payload) >= {"delta", "gamma", "theta", "vega"}

    expired = json.loads(analyze_options(90, 100, 0, option_type="put"))
    assert expired["status"] == "degenerate"
    assert expired["price"] == 10
    assert "warning" in expired

    invalid = json.loads(analyze_options(100, 100, -1))
    assert invalid["status"] == "error"


def test_pattern_recognition_reads_backtest_ohlcv(tmp_path: Path) -> None:
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    frame = pd.DataFrame(
        {
            "open": [10, 11, 12, 11, 10, 11, 12],
            "high": [11, 12, 13, 12, 11, 12, 13],
            "low": [9, 10, 11, 10, 9, 10, 11],
            "close": [10, 11, 12, 11, 10, 11, 12],
            "volume": [100] * 7,
        },
        index=pd.date_range("2026-01-01", periods=7),
    )
    frame.to_csv(artifacts / "ohlcv_TEST.csv")

    payload = json.loads(run_pattern(str(tmp_path), "peaks_valleys,candlestick", 2))

    assert payload["status"] == "ok"
    assert payload["patterns"] == ["peaks_valleys", "candlestick"]
    assert set(payload["results"]["TEST"]) == {"peaks_valleys", "candlestick"}


def test_backtest_handler_runs_real_isolated_worker(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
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
                    "sources": [{"symbol": "AAPL.US", "type": "csv", "path": str(data_path)}]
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
        "        return {code: pd.Series([1.0, 1.0, 0.0, 0.0], index=frame.index) "
        "for code, frame in data_map.items()}\n",
        encoding="utf-8",
    )

    payload = json.loads(run_backtest(str(run_dir)))

    assert payload["status"] == "ok"
    assert payload["metrics"]["trade_count"] == 1
    assert payload["artifacts"]["metrics.csv"].endswith("/artifacts/metrics.csv")


def test_research_handlers_fail_closed(tmp_path: Path) -> None:
    missing = json.loads(run_backtest(str(tmp_path / "missing")))
    assert missing["status"] == "error"
    assert missing["error_type"] == "FileNotFoundError"

    patterns = json.loads(run_pattern(str(tmp_path), "all"))
    assert patterns["status"] == "error"
    assert "No OHLCV data" in patterns["error"]
