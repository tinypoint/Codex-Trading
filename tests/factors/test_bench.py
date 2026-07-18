from __future__ import annotations

import numpy as np
import pandas as pd

from codex_trading.factors.bench import forward_returns, run_bench


def _panel(rows: int = 40, columns: int = 8) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(42)
    index = pd.date_range("2024-01-01", periods=rows)
    names = [f"S{index}" for index in range(columns)]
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


def test_forward_returns_are_future_aligned_without_mutating_panel():
    panel = _panel()
    result = forward_returns(panel, 2)

    assert result.iloc[0, 0] == panel["close"].iloc[2, 0] / panel["close"].iloc[0, 0] - 1
    assert result.iloc[-2:].isna().all().all()


def test_bench_returns_baseline_summary_for_selected_alphas():
    progress: list[tuple[int, int, str]] = []
    result = run_bench(
        "alpha101",
        _panel(),
        only=["alpha101_001", "alpha101_005"],
        on_progress=lambda done, total, alpha_id: progress.append((done, total, alpha_id)),
    )

    assert result["status"] == "ok"
    assert result["n_alphas_tested"] + result["n_skipped"] == 2
    assert result["alive"] + result["reversed"] + result["dead"] == result["n_alphas_tested"]
    assert progress[-1][:2] == (2, 2)
