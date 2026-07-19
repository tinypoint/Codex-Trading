from __future__ import annotations

import asyncio
import threading
import time
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from codex_trading.factors.registry import get_default_registry
from codex_trading.server.alpha import AlphaJobError, AlphaJobManager
from codex_trading.server.api import alpha as alpha_api
from codex_trading.server.app import create_app
from codex_trading.server.settings import ServerSettings


def _panel_loader(universe: str, period: str) -> tuple[dict[str, pd.DataFrame], dict[str, object]]:
    rng = np.random.default_rng(7)
    index = pd.date_range("2024-01-01", periods=300)
    columns = [f"S{number:02d}" for number in range(20)]
    close = pd.DataFrame(
        100 * np.exp(np.cumsum(rng.normal(0, 0.01, (300, 20)), axis=0)),
        index=index,
        columns=columns,
    )
    panel = {
        "close": close,
        "open": close * (1 + rng.normal(0, 0.002, (300, 20))),
        "high": close * 1.01,
        "low": close * 0.99,
        "volume": pd.DataFrame(rng.integers(100, 1000, (300, 20)), index=index, columns=columns),
        "vwap": close,
    }
    return panel, {
        "universe": universe,
        "period": period,
        "scope": "offline_fixture",
        "symbols": columns,
        "input_fingerprint": "fixture-v1",
    }


def _app(tmp_path, manager: AlphaJobManager | None = None):
    home = tmp_path / ".codex"
    home.mkdir()
    settings = ServerSettings(
        repository_root=tmp_path,
        codex_home=home,
        frontend_dist=tmp_path / "frontend" / "dist",
    )
    app = create_app(settings=settings, codex=SimpleNamespace())
    if manager is not None:
        app.state.alpha_jobs = manager
    return app


def test_alpha_list_and_detail_use_migrated_461_registry(tmp_path) -> None:
    with TestClient(_app(tmp_path), client=("127.0.0.1", 50000)) as client:
        listed = client.get("/alpha/list?limit=1000")
        assert listed.status_code == 200
        assert listed.json()["total"] == 461
        assert listed.json()["returned"] == 461
        detail = client.get("/alpha/alpha101_001")
        assert detail.status_code == 200
        assert detail.json()["alpha"]["zoo"] == "alpha101"
        assert "def compute" in detail.json()["source_code"]
        assert client.get("/alpha/not/a/path").status_code == 404


def test_alpha_compare_sse_is_reproducible_on_offline_panel(tmp_path) -> None:
    manager = AlphaJobManager(
        registry=get_default_registry(), panel_loader=_panel_loader, timeout_seconds=10
    )
    with TestClient(_app(tmp_path, manager), client=("127.0.0.1", 50000)) as client:
        created = client.post(
            "/alpha/compare",
            json={
                "alpha_ids": ["alpha101_001", "alpha101_002"],
                "universe": "sp500",
                "period": "2024-2025",
                "sort": "ir",
            },
        )
        assert created.status_code == 202
        stream = client.get(f"/alpha/compare/{created.json()['job_id']}/stream")
        assert stream.status_code == 200
        assert "event: progress" in stream.text
        assert "event: result" in stream.text
        assert "event: done" in stream.text
        assert '"input_fingerprint": "fixture-v1"' in stream.text
        assert "NaN" not in stream.text


def test_alpha_job_errors_emit_error_event_and_request_limits_apply(tmp_path) -> None:
    def failed_loader(
        _universe: str, _period: str
    ) -> tuple[dict[str, pd.DataFrame], dict[str, object]]:
        raise AlphaJobError("offline fixture provider unavailable")

    manager = AlphaJobManager(panel_loader=failed_loader, timeout_seconds=10)
    with TestClient(_app(tmp_path, manager), client=("127.0.0.1", 50000)) as client:
        created = client.post(
            "/alpha/bench",
            json={"zoo": "alpha101", "universe": "sp500", "period": "2024-2025"},
        )
        stream = client.get(f"/alpha/bench/{created.json()['job_id']}/stream")
        assert "event: error" in stream.text
        assert "offline fixture provider unavailable" in stream.text
        assert "event: done" in stream.text
        assert (
            client.post(
                "/alpha/compare",
                json={
                    "alpha_ids": ["alpha101_001"] * 2,
                    "universe": "sp500",
                    "period": "2024-2025",
                },
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/alpha/bench",
                json={"zoo": "alpha101", "universe": "sp500", "period": "2000-2025"},
            ).status_code
            == 422
        )


@pytest.mark.asyncio
async def test_alpha_jobs_are_bounded_and_cancellable() -> None:
    release = threading.Event()

    def slow_loader(
        _universe: str, _period: str
    ) -> tuple[dict[str, pd.DataFrame], dict[str, object]]:
        release.wait(timeout=2)
        return _panel_loader("sp500", "2024-2025")

    manager = AlphaJobManager(panel_loader=slow_loader, max_active=1, timeout_seconds=10)
    first = manager.start(
        "bench", {"zoo": "alpha101", "universe": "sp500", "period": "2024-2025", "top": 2}
    )
    with pytest.raises(AlphaJobError, match="too many"):
        manager.start(
            "bench",
            {"zoo": "alpha101", "universe": "sp500", "period": "2024-2025", "top": 2},
        )
    assert manager.cancel(first, "test cancellation") is True
    assert manager.snapshot(first)["status"] == "cancelled"  # type: ignore[index]
    # Cancellation is cooperative. The loader thread cannot be hard-killed and
    # retains its slot until it actually returns.
    with pytest.raises(AlphaJobError, match="too many"):
        manager.start(
            "bench",
            {"zoo": "alpha101", "universe": "sp500", "period": "2024-2025", "top": 2},
        )
    release.set()
    for _ in range(100):
        if manager.snapshot(first)["worker_inflight"] is False:  # type: ignore[index]
            break
        await asyncio.sleep(0.01)
    third = manager.start(
        "bench", {"zoo": "alpha101", "universe": "sp500", "period": "2024-2025", "top": 2}
    )
    assert third
    await manager.shutdown()


@pytest.mark.asyncio
async def test_alpha_shutdown_is_bounded_while_worker_drains() -> None:
    release = threading.Event()

    def stuck_loader(
        _universe: str, _period: str
    ) -> tuple[dict[str, pd.DataFrame], dict[str, object]]:
        release.wait(timeout=2)
        return _panel_loader("sp500", "2024-2025")

    manager = AlphaJobManager(
        panel_loader=stuck_loader,
        max_active=1,
        timeout_seconds=0.02,
        shutdown_drain_seconds=0.03,
    )
    job_id = manager.start(
        "bench", {"zoo": "alpha101", "universe": "sp500", "period": "2024-2025", "top": 2}
    )
    await asyncio.sleep(0.04)
    assert manager.snapshot(job_id)["status"] == "error"  # type: ignore[index]
    assert manager.snapshot(job_id)["worker_inflight"] is True  # type: ignore[index]
    assert not manager.tasks
    with pytest.raises(AlphaJobError, match="too many"):
        manager.start(
            "bench",
            {"zoo": "alpha101", "universe": "sp500", "period": "2024-2025", "top": 2},
        )
    started = time.monotonic()
    await manager.shutdown()
    assert time.monotonic() - started < 0.2
    assert manager.snapshot(job_id)["shutdown_drain_timed_out"] is True  # type: ignore[index]
    release.set()


@pytest.mark.asyncio
async def test_alpha_terminal_jobs_have_absolute_capacity() -> None:
    def failed_loader(
        _universe: str, _period: str
    ) -> tuple[dict[str, pd.DataFrame], dict[str, object]]:
        raise AlphaJobError("fixture failure")

    manager = AlphaJobManager(
        panel_loader=failed_loader, terminal_capacity=3, terminal_ttl_seconds=3600
    )
    for _ in range(10):
        manager.start(
            "bench",
            {"zoo": "alpha101", "universe": "sp500", "period": "2024-2025", "top": 2},
        )
        for _attempt in range(100):
            if not any(job.get("worker_inflight") for job in manager.jobs.values()):
                break
            await asyncio.sleep(0.005)
    assert len(manager.jobs) <= 3
    assert all(job["status"] == "error" for job in manager.jobs.values())
    await manager.shutdown()


def test_alpha_detail_source_is_bounded_and_exception_safe(tmp_path, monkeypatch) -> None:
    registry = get_default_registry()
    monkeypatch.setattr(registry, "get_source", lambda _alpha_id: "界" * 100_001)
    monkeypatch.setattr(alpha_api, "get_default_registry", lambda: registry)
    with TestClient(_app(tmp_path), client=("127.0.0.1", 50000)) as client:
        source = client.get("/alpha/alpha101_001").json()["source_code"]
        assert source.endswith("# source truncated by API safety limit\n")
        assert len(source.encode("utf-8")) <= 200_100

        monkeypatch.setattr(
            registry, "get_source", lambda _alpha_id: (_ for _ in ()).throw(OSError("secret path"))
        )
        assert client.get("/alpha/alpha101_001").json()["source_code"] == "# source unavailable"
