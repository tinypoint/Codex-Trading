from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import codex_trading.server.runs as runs_module
from codex_trading.backtest.runner import run_backtest_directory
from codex_trading.server.api import runs as runs_api
from codex_trading.server.app import create_app
from codex_trading.server.runs import (
    ArtifactTooLarge,
    InvalidRunId,
    RunArtifactStore,
    UnsafeRunPath,
)
from codex_trading.server.settings import ServerSettings


def _write_local_run(run_dir: Path) -> None:
    run_dir.mkdir(parents=True)
    data_path = run_dir / "data.csv"
    data_path.write_text(
        "date,open,high,low,close,volume\n"
        "2026-01-01,10,10.5,9.5,10,1000\n"
        "2026-01-02,11,11.5,10.5,11,1100\n"
        "2026-01-03,12,12.5,11.5,12,1200\n"
        "2026-01-04,13,13.5,12.5,13,1300\n",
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
    code = run_dir / "code"
    code.mkdir()
    (code / "signal_engine.py").write_text(
        "import pandas as pd\n\n"
        "class SignalEngine:\n"
        "    def generate(self, data_map):\n"
        "        return {code: pd.Series([1.0, 1.0, 0.0, 0.0], index=frame.index) "
        "for code, frame in data_map.items()}\n",
        encoding="utf-8",
    )


def _client(tmp_path: Path, runs_root: Path) -> TestClient:
    codex_home = tmp_path / ".codex"
    codex_home.mkdir(exist_ok=True)
    settings = ServerSettings(
        repository_root=tmp_path,
        codex_home=codex_home,
        frontend_dist=tmp_path / "frontend" / "dist",
        runs_dir=runs_root,
    )
    return TestClient(
        create_app(settings=settings, codex=SimpleNamespace()),
        client=("127.0.0.1", 50000),
    )


def test_real_local_backtest_flows_through_list_detail_and_chart_api(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    run_dir = runs_root / "fixture-run"
    _write_local_run(run_dir)
    metrics = run_backtest_directory(run_dir)
    assert metrics["trade_count"] == 1

    with _client(tmp_path, runs_root) as client:
        listed = client.get("/runs?limit=100")
        assert listed.status_code == 200
        assert listed.json()[0]["run_id"] == "fixture-run"
        assert listed.json()[0]["total_return"] == pytest.approx(metrics["total_return"])

        summary = client.get("/runs/fixture-run?chart_payload=summary")
        assert summary.status_code == 200
        payload = summary.json()
        assert payload["status"] == "success"
        assert payload["metrics"]["trade_count"] == 1
        assert payload["chart_symbols"] == ["AAPL.US"]
        assert payload["price_series"] == {}
        assert len(payload["equity_curve"]) == 4
        assert len(payload["trade_log"]) == 2
        assert payload["run_card"]["schema_version"] == "0.1"
        assert payload["validation"] is None
        assert payload["warnings"] == [
            "state.json missing; status inferred from the persisted artifact contract"
        ]

        chart = client.get("/runs/fixture-run?chart_symbol=AAPL.US")
        assert chart.status_code == 200
        assert len(chart.json()["price_series"]["AAPL.US"]) == 4
        assert len(chart.json()["trade_markers"]) == 2
        assert set(chart.json()["indicator_series"]["AAPL.US"]) == {"ma5", "ma20"}

        source = client.get("/runs/fixture-run/code")
        assert source.status_code == 200
        assert "class SignalEngine" in source.json()["signal_engine.py"]
        assert client.get("/runs/fixture-run/pine").json() == {
            "exists": False,
            "content": None,
        }


def test_list_runs_reads_only_newest_bounded_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "runs"
    for index, run_id in enumerate(("old", "middle", "new"), start=1):
        run = root / run_id
        artifacts = run / "artifacts"
        artifacts.mkdir(parents=True)
        (run / "config.json").write_text(
            json.dumps({"prompt": run_id, "codes": [run_id.upper()]}), encoding="utf-8"
        )
        (artifacts / "metrics.csv").write_text("total_return,sharpe\n0.1,1.2\n", encoding="utf-8")
        (artifacts / "equity.csv").write_text("not parsed by list", encoding="utf-8")
        (artifacts / "trades.csv").write_text("not parsed by list", encoding="utf-8")
        (artifacts / "price_series.csv").write_text("not parsed by list", encoding="utf-8")
        os.utime(run, ns=(index * 1_000_000_000, index * 1_000_000_000))

    store = RunArtifactStore(root)
    monkeypatch.setattr(
        store,
        "_optional_csv",
        lambda *_args, **_kwargs: pytest.fail("list_runs must not parse report-sized CSVs"),
    )
    original = store._list_item
    parsed: list[str] = []

    def tracked(run_id: str) -> dict[str, object]:
        parsed.append(run_id)
        return original(run_id)

    monkeypatch.setattr(store, "_list_item", tracked)
    rows = store.list_runs(2)
    assert [row["run_id"] for row in rows] == ["new", "middle"]
    assert parsed == ["new", "middle"]
    assert rows[0]["codes"] == ["NEW"]


@pytest.mark.asyncio
async def test_runs_route_moves_slow_store_work_off_event_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    order: list[str] = []

    class SlowStore:
        def list_runs(self, limit: int) -> list[dict[str, object]]:
            order.append("store-start")
            time.sleep(0.05)
            order.append("store-done")
            return [{"run_id": "run-1", "limit": limit}]

    monkeypatch.setattr(runs_api, "_store", lambda _request: SlowStore())

    async def tick() -> None:
        await asyncio.sleep(0.005)
        order.append("event-loop-tick")

    response, _ = await asyncio.gather(
        runs_api.list_runs(SimpleNamespace(), limit=1),
        tick(),
    )
    assert response == [{"run_id": "run-1", "limit": 1}]
    assert order == ["store-start", "event-loop-tick", "store-done"]


@pytest.mark.parametrize("run_id", ["", ".", "..", "../outside", "a/b", "a\\b"])
def test_run_id_rejects_path_shapes(tmp_path: Path, run_id: str) -> None:
    with pytest.raises(InvalidRunId):
        RunArtifactStore(tmp_path / "runs").detail(run_id)


def test_run_directory_symlink_escape_is_forbidden(tmp_path: Path) -> None:
    root = tmp_path / "runs"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "evil").symlink_to(outside, target_is_directory=True)
    with pytest.raises(UnsafeRunPath, match="escapes"):
        RunArtifactStore(root).detail("evil")


def test_artifact_and_code_symlink_escape_is_forbidden(tmp_path: Path) -> None:
    root = tmp_path / "runs"
    run = root / "safe"
    (run / "artifacts").mkdir(parents=True)
    (run / "code").mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    (run / "artifacts" / "metrics.csv").symlink_to(outside)
    with pytest.raises(UnsafeRunPath):
        RunArtifactStore(root).detail("safe")

    (run / "artifacts" / "metrics.csv").unlink()
    (run / "code" / "signal_engine.py").symlink_to(outside)
    with pytest.raises(UnsafeRunPath):
        RunArtifactStore(root).code("safe")


def test_malformed_optional_artifacts_are_explicit_warnings(tmp_path: Path) -> None:
    root = tmp_path / "runs"
    run = root / "malformed"
    (run / "artifacts").mkdir(parents=True)
    (run / "config.json").write_text("{not-json", encoding="utf-8")
    (run / "run_card.json").write_text("[1, 2]", encoding="utf-8")
    (run / "artifacts" / "metrics.csv").write_bytes(b"metric\n\xff")
    detail = RunArtifactStore(root).detail("malformed", chart_payload="summary")
    assert detail["metrics"] is None
    assert any(
        "config.json" in warning and "malformed JSON" in warning for warning in detail["warnings"]
    )
    assert any(
        "run_card.json" in warning and "JSON object" in warning for warning in detail["warnings"]
    )
    assert any(
        "metrics.csv" in warning and "malformed CSV" in warning for warning in detail["warnings"]
    )


def test_oversized_source_and_pine_are_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "runs"
    run = root / "large"
    (run / "code").mkdir(parents=True)
    (run / "artifacts").mkdir()
    (run / "code" / "signal_engine.py").write_text("x" * 32, encoding="utf-8")
    (run / "artifacts" / "strategy.pine").write_text("x" * 32, encoding="utf-8")
    monkeypatch.setattr(runs_module, "_MAX_SOURCE_BYTES", 16)
    store = RunArtifactStore(root)
    with pytest.raises(ArtifactTooLarge):
        store.code("large")
    with pytest.raises(ArtifactTooLarge):
        store.pine("large")


def test_run_api_maps_security_and_size_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "runs"
    run = root / "large"
    (run / "artifacts").mkdir(parents=True)
    (run / "artifacts" / "strategy.pine").write_text("x" * 32, encoding="utf-8")
    monkeypatch.setattr(runs_module, "_MAX_SOURCE_BYTES", 16)
    with _client(tmp_path, root) as client:
        assert client.get("/runs/%2E%2E").status_code in {400, 404}
        response = client.get("/runs/large/pine")
        assert response.status_code == 413
        assert "exceeds" in response.json()["detail"]
