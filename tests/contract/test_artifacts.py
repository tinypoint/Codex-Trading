from __future__ import annotations

from pathlib import Path

import pytest

from codex_trading.artifacts.contracts import (
    ARTIFACTS_SPEC,
    REQUIRED_ARTIFACTS,
    ArtifactLayout,
    expand_artifacts_spec,
)


def test_baseline_required_artifacts_and_paths_are_preserved() -> None:
    expanded = expand_artifacts_spec(ARTIFACTS_SPEC)

    assert frozenset({"equity", "metrics", "trades"}) == REQUIRED_ARTIFACTS
    assert expanded["equity"]["path"] == "artifacts/equity.csv"
    assert expanded["metrics"]["path"] == "artifacts/metrics.csv"
    assert expanded["trades"]["path"] == "artifacts/trades.csv"
    assert expanded["equity"]["required"] is True
    assert expanded["positions"]["required"] is False


def test_baseline_metric_schema_is_preserved() -> None:
    columns = expand_artifacts_spec(ARTIFACTS_SPEC)["metrics"]["columns"]
    assert [column["name"] for column in columns] == [
        "final_value",
        "total_return",
        "annual_return",
        "max_drawdown",
        "sharpe",
        "win_rate",
        "trade_count",
    ]


def test_layout_rejects_paths_outside_run_directory(tmp_path: Path) -> None:
    layout = ArtifactLayout(tmp_path / "run")
    with pytest.raises(ValueError, match="escapes run directory"):
        layout.resolve("../secret")


def test_layout_creates_baseline_directories(tmp_path: Path) -> None:
    layout = ArtifactLayout(tmp_path / "run")
    layout.ensure()

    assert layout.code_dir.is_dir()
    assert layout.artifacts_dir.is_dir()
    assert layout.reports_dir.is_dir()
    assert layout.logs_dir.is_dir()
