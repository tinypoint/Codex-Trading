from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from codex_trading.factors.bench import run_bench
from codex_trading.journal.analysis import analyze_trade_journal
from codex_trading.mcp.server import mcp
from codex_trading.shadow_account import (
    extract_shadow_profile,
    render_signal_engine,
    validate_generated,
)


def _write_backtest_run(run_dir: Path, symbol: str) -> None:
    dates = pd.date_range("2025-01-01", periods=14, freq="D")
    prices = np.linspace(10.0, 12.6, len(dates))
    data = pd.DataFrame(
        {
            "date": dates.date,
            "open": prices,
            "high": prices + 0.2,
            "low": prices - 0.2,
            "close": prices,
            "volume": 1_000_000,
        }
    )
    data_path = run_dir / "data.csv"
    data.to_csv(data_path, index=False)
    config = {
        "source": "local",
        "codes": [symbol],
        "start_date": str(dates[0].date()),
        "end_date": str(dates[-1].date()),
        "initial_cash": 1_000_000,
        "slippage_us": 0.0,
        "slippage_cn": 0.0,
        "slippage_crypto": 0.0,
        "validation": {"monte_carlo": {"n_simulations": 32, "seed": 7}},
        "data_bridge": {"sources": [{"symbol": symbol, "type": "csv", "path": str(data_path)}]},
    }
    (run_dir / "config.json").write_text(json.dumps(config), encoding="utf-8")
    code_dir = run_dir / "code"
    code_dir.mkdir()
    (code_dir / "signal_engine.py").write_text(
        "import pandas as pd\n\n"
        "class SignalEngine:\n"
        "    def generate(self, data_map):\n"
        "        return {\n"
        "            code: pd.Series(([1.0, 0.0] * 7), index=frame.index)\n"
        "            for code, frame in data_map.items()\n"
        "        }\n",
        encoding="utf-8",
    )


@pytest.mark.anyio
@pytest.mark.parametrize("symbol", ["600519.SH", "AAPL.US", "BTC-USDT"])
async def test_mcp_signal_engine_backtest_covers_primary_markets(
    tmp_path: Path,
    symbol: str,
) -> None:
    run_dir = tmp_path / symbol
    run_dir.mkdir()
    _write_backtest_run(run_dir, symbol)

    tools = await mcp.get_tools()
    result = await tools["backtest"].run({"run_dir": str(run_dir)})
    payload = json.loads(result.structured_content["result"])

    assert payload["status"] == "ok", payload
    artifacts = {Path(path).name for path in payload["artifacts"].values()}
    assert {"metrics.csv", "equity.csv", "trades.csv", "validation.json"} <= artifacts
    metrics = pd.read_csv(run_dir / "artifacts" / "metrics.csv")
    assert {"total_return", "sharpe", "max_drawdown", "trade_count"} <= set(metrics.columns)
    assert int(metrics.iloc[0]["trade_count"]) >= 3
    validation = json.loads((run_dir / "artifacts" / "validation.json").read_text())
    assert validation["monte_carlo"]["n_trades"] >= 3
    assert "p_value_sharpe" in validation["monte_carlo"]


@pytest.mark.anyio
async def test_backtest_failure_names_the_missing_contract_artifact(tmp_path: Path) -> None:
    run_dir = tmp_path / "broken"
    run_dir.mkdir()
    (run_dir / "config.json").write_text(
        json.dumps({"source": "local", "codes": ["AAPL.US"]}),
        encoding="utf-8",
    )

    tools = await mcp.get_tools()
    result = await tools["backtest"].run({"run_dir": str(run_dir)})
    payload = json.loads(result.structured_content["result"])

    assert payload["status"] == "error"
    assert "signal_engine.py" in payload["error"]


def _alpha_panel(rows: int = 48, columns: int = 8) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(42)
    index = pd.date_range("2025-01-01", periods=rows)
    names = [f"S{number}" for number in range(columns)]
    close = pd.DataFrame(
        100 + np.cumsum(rng.normal(size=(rows, columns)), axis=0),
        index=index,
        columns=names,
    )
    open_ = close.shift(1).bfill()
    high = np.maximum(close, open_) + 1
    low = np.minimum(close, open_) - 1
    volume = pd.DataFrame(
        rng.integers(1_000, 10_000, size=(rows, columns)),
        index=index,
        columns=names,
        dtype=float,
    )
    return {
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
        "amount": volume * close,
        "vwap": (open_ + high + low + close) / 4,
    }


def test_alpha_zoo_bench_runs_representative_registry_entries() -> None:
    result = run_bench(
        "alpha101",
        _alpha_panel(),
        only=["alpha101_001", "alpha101_005"],
    )

    assert result["status"] == "ok"
    assert result["n_alphas_tested"] + result["n_skipped"] == 2
    assert result["alive"] + result["reversed"] + result["dead"] == result["n_alphas_tested"]


def _write_profitable_journal(path: Path) -> Path:
    rows: list[dict[str, object]] = []
    for symbol_index, symbol in enumerate(("600519", "000001", "300750", "600036", "000858")):
        for trade_index in range(3):
            buy_day = 1 + trade_index * 4
            sell_day = buy_day + 2
            for day, side, price in ((buy_day, "买入", 10.0), (sell_day, "卖出", 10.2)):
                amount = 100 * price
                rows.append(
                    {
                        "成交时间": f"2026-01-{day:02d} 10:{symbol_index:02d}:00",
                        "证券代码": symbol,
                        "证券名称": f"标的{symbol}",
                        "操作": side,
                        "成交数量": 100,
                        "成交价格": price,
                        "成交金额": amount,
                        "手续费": round(amount * 0.00025, 2),
                        "印花税": round(amount * 0.001, 2) if side == "卖出" else 0.0,
                        "过户费": 0.0,
                    }
                )
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def test_journal_to_shadow_to_generated_signal_engine(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from codex_trading.market_data.loaders.base import NoAvailableSourceError

    monkeypatch.setenv("VIBE_TRADING_ALLOWED_FILE_ROOTS", str(tmp_path))
    monkeypatch.setattr(
        "codex_trading.market_data.loaders.registry.resolve_loader",
        lambda market: (_ for _ in ()).throw(NoAvailableSourceError(f"offline: {market}")),
    )
    journal = _write_profitable_journal(tmp_path / "journal.csv")

    analysis = json.loads(analyze_trade_journal(str(journal)))
    profile = extract_shadow_profile(journal, min_support=2)
    source = render_signal_engine(profile)
    valid, error = validate_generated(source)

    assert analysis["status"] == "ok"
    assert analysis["profile"]["total_roundtrips"] == 15
    assert profile.profitable_roundtrips == 15
    assert profile.rules
    assert valid, error
    assert "class SignalEngine" in source


@pytest.mark.anyio
async def test_readonly_account_queries_include_success_and_explicit_failure() -> None:
    tools = await mcp.get_tools()
    inventory_result = await tools["trading_connections"].run({})
    inventory = json.loads(inventory_result.structured_content["result"])
    failure_result = await tools["trading_account"].run({"connection": "unknown-profile"})
    failure = json.loads(failure_result.structured_content["result"])

    assert inventory["status"] == "ok"
    assert inventory["profiles"]
    assert all(profile["readonly"] for profile in inventory["profiles"])
    assert failure["status"] == "error"
    assert "unknown trading connector profile" in failure["error"]
