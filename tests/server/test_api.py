from __future__ import annotations

import asyncio
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from codex_trading.server.api.health import system_status
from codex_trading.server.app import create_app
from codex_trading.server.codex.approvals import ApprovalBroker
from codex_trading.server.codex.events import EventHub
from codex_trading.server.settings import ServerSettings


class FakeRpc:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((method, params))
        if method == "thread/list":
            return {
                "data": [
                    {
                        "id": "thread-1",
                        "name": "Research",
                        "preview": "hello",
                        "status": "idle",
                        "createdAt": 1_700_000_000,
                        "updatedAt": 1_700_000_001,
                    }
                ]
            }
        if method == "thread/start":
            return {
                "thread": {
                    "id": "thread-2",
                    "preview": "",
                    "status": "idle",
                    "createdAt": 1_700_000_002,
                    "updatedAt": 1_700_000_002,
                }
            }
        if method == "thread/read":
            return {
                "thread": {
                    "id": params["threadId"],
                    "createdAt": 1_700_000_000,
                    "turns": [
                        {
                            "id": "turn-old",
                            "startedAt": 1_700_000_003,
                            "items": [
                                {
                                    "id": "u1",
                                    "type": "userMessage",
                                    "content": [{"type": "text", "text": "price?"}],
                                },
                                {"id": "a1", "type": "agentMessage", "text": "42"},
                            ],
                        }
                    ],
                }
            }
        if method == "turn/start":
            return {"turn": {"id": "turn-new", "status": "inProgress", "items": []}}
        if method == "turn/steer":
            return {"turnId": params["expectedTurnId"]}
        return {}


class FakeCodex:
    def __init__(self, root: Path) -> None:
        self.repository_root = root
        self.events = EventHub()
        self.approvals = ApprovalBroker(self.events, root, timeout_seconds=1)
        self.rpc = FakeRpc()
        self.active_turns: dict[str, str] = {}
        self.loaded_threads: set[str] = set()
        self.running = True
        self.initialized = True
        self.last_error = None
        self.ensure_started_calls = 0

    async def ensure_started(self) -> None:
        self.ensure_started_calls += 1
        self.running = True
        self.initialized = True


def _settings(tmp_path: Path) -> ServerSettings:
    codex_home = tmp_path / ".codex"
    codex_home.mkdir()
    (codex_home / "config.toml").write_text('sandbox_mode = "workspace-write"\n')
    return ServerSettings(
        repository_root=tmp_path,
        codex_home=codex_home,
        frontend_dist=tmp_path / "frontend" / "dist",
        codex_command=("codex", "app-server", "--stdio"),
    )


def test_session_compatibility_api_maps_to_app_server(tmp_path: Path) -> None:
    codex = FakeCodex(tmp_path)
    with TestClient(
        create_app(settings=_settings(tmp_path), codex=codex),
        client=("127.0.0.1", 50000),
    ) as client:
        listed = client.get("/sessions")
        assert listed.status_code == 200
        assert listed.json()[0]["session_id"] == "thread-1"

        created = client.post("/sessions", json={"title": "New chat"})
        assert created.status_code == 201
        assert created.json()["session_id"] == "thread-2"

        history = client.get("/sessions/thread-1/messages")
        assert [message["content"] for message in history.json()] == ["price?", "42"]

        sent = client.post("/sessions/thread-1/messages", json={"content": "continue"})
        assert sent.status_code == 202
        assert sent.json()["attempt_id"] == "turn-new"
        assert codex.active_turns["thread-1"] == "turn-new"

        steered = client.post("/sessions/thread-1/steer", json={"content": "also compare MSFT"})
        assert steered.status_code == 202
        assert steered.json()["attempt_id"] == "turn-new"

        cancelled = client.post("/sessions/thread-1/cancel")
        assert cancelled.json()["status"] == "interrupt_requested"

    methods = [method for method, _params in codex.rpc.calls]
    assert methods == [
        "thread/list",
        "thread/start",
        "thread/name/set",
        "thread/read",
        "thread/resume",
        "turn/start",
        "turn/steer",
        "turn/interrupt",
    ]


def test_health_and_system_status_do_not_expose_credentials(tmp_path: Path) -> None:
    codex = FakeCodex(tmp_path)
    with TestClient(
        create_app(settings=_settings(tmp_path), codex=codex),
        client=("127.0.0.1", 50000),
    ) as client:
        assert client.get("/health").json()["status"] == "ok"
        status = client.get("/api/system/status").json()
        assert status["app_server_initialized"] is True
        assert status["config_present"] is True
        assert "token" not in str(status).lower()
        assert status["expected_mcp_tools"] == 37
        assert set(status["environment"]) == {"tushare", "alpha_vantage", "finnhub", "longbridge"}
        assert all(isinstance(value, bool) for value in status["environment"].values())


def test_production_static_files_use_spa_fallback_only_for_html(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    settings.frontend_dist.mkdir(parents=True)
    (settings.frontend_dist / "index.html").write_text("<title>Codex-Trading</title>")
    codex = FakeCodex(tmp_path)
    with TestClient(
        create_app(settings=settings, codex=codex), client=("127.0.0.1", 50000)
    ) as client:
        page = client.get("/agent", headers={"Accept": "text/html"})
        assert page.status_code == 200
        assert "Codex-Trading" in page.text
        missing_api = client.get("/live/status", headers={"Accept": "application/json"})
        assert missing_api.status_code == 404
        assert missing_api.headers["content-type"].startswith("application/json")


def test_session_api_recovers_unavailable_app_server_before_request(tmp_path: Path) -> None:
    codex = FakeCodex(tmp_path)
    codex.running = False
    codex.initialized = False
    codex.last_error = "previous child exited"
    with TestClient(
        create_app(settings=_settings(tmp_path), codex=codex),
        client=("127.0.0.1", 50000),
    ) as client:
        response = client.get("/sessions")
    assert response.status_code == 200
    assert codex.ensure_started_calls == 1


def test_http_gateway_rejects_non_loopback_clients(tmp_path: Path) -> None:
    codex = FakeCodex(tmp_path)
    with TestClient(
        create_app(settings=_settings(tmp_path), codex=codex),
        client=("203.0.113.10", 50000),
    ) as client:
        response = client.get("/health")
    assert response.status_code == 403
    assert "remote HTTP access is disabled" in response.json()["detail"]


def test_approval_api_lists_pending_and_enforces_terminal_statuses(tmp_path: Path) -> None:
    codex = FakeCodex(tmp_path)
    approval_task: asyncio.Task[dict[str, Any]] | None = None

    async def seed() -> str:
        nonlocal approval_task
        approval_task = asyncio.create_task(
            codex.approvals.request(
                1,
                "item/commandExecution/requestApproval",
                {
                    "threadId": "thread-1",
                    "turnId": "turn-1",
                    "itemId": "item-1",
                    "command": "echo safe",
                    "startedAtMs": 1,
                },
            )
        )
        await asyncio.sleep(0)
        return codex.approvals.pending_for_thread("thread-1")[0]["approval_id"]

    async def approval_result() -> dict[str, Any]:
        assert approval_task is not None
        return await approval_task

    with TestClient(
        create_app(settings=_settings(tmp_path), codex=codex),
        client=("127.0.0.1", 50000),
    ) as client:
        approval_id = client.portal.call(seed)
        pending = client.get("/sessions/thread-1/approvals")
        assert pending.status_code == 200
        assert pending.json()[0]["approval_id"] == approval_id
        decided = client.post(
            f"/sessions/thread-1/approvals/{approval_id}", json={"decision": "accept"}
        )
        assert decided.status_code == 200
        assert client.portal.call(approval_result) == {"decision": "accept"}
        duplicate = client.post(
            f"/sessions/thread-1/approvals/{approval_id}", json={"decision": "decline"}
        )
        assert duplicate.status_code == 409
        wrong_thread = client.post(
            f"/sessions/other/approvals/{approval_id}", json={"decision": "decline"}
        )
        assert wrong_thread.status_code == 404


@pytest.mark.asyncio
async def test_system_status_version_lookup_does_not_block_event_loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(tmp_path)
    codex = FakeCodex(tmp_path)
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(codex=codex, settings=settings))
    )
    monkeypatch.setattr("codex_trading.server.api.health.shutil.which", lambda _name: "/codex")

    def slow_version(*_args: Any, **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        time.sleep(0.15)
        return subprocess.CompletedProcess(["codex", "--version"], 0, "codex 1.0\n", "")

    monkeypatch.setattr("codex_trading.server.api.health.subprocess.run", slow_version)
    task = asyncio.create_task(system_status(request))
    await asyncio.sleep(0.02)
    assert not task.done()
    result = await task
    assert result["codex_version"] == "codex 1.0"
