from __future__ import annotations

import asyncio
import json
import sys
import textwrap
from collections.abc import Callable
from pathlib import Path

import pytest

from codex_trading.server.codex.process import CodexAppServer


class _Writer:
    def __init__(self) -> None:
        self.messages: list[dict[str, object]] = []

    def write(self, payload: bytes) -> None:
        self.messages.append(json.loads(payload))

    async def drain(self) -> None:
        return None


def test_app_server_stderr_redacts_paths_and_credentials(tmp_path: Path) -> None:
    home = tmp_path / ".codex"
    server = CodexAppServer(
        command=("codex", "app-server"),
        repository_root=tmp_path,
        codex_home=home,
    )
    message = f"failed at {home}/auth.json api_key=secret-value"
    sanitized = server._sanitize_stderr(message)
    assert str(tmp_path) not in sanitized
    assert "secret-value" not in sanitized
    assert "$CODEX_HOME/auth.json" in sanitized
    assert "api_key=[REDACTED]" in sanitized


@pytest.mark.asyncio
async def test_turn_notifications_own_active_turn_lifecycle(tmp_path: Path) -> None:
    server = CodexAppServer(
        command=("codex", "app-server"),
        repository_root=tmp_path,
        codex_home=tmp_path / ".codex",
    )
    await server._handle_notification(
        "turn/started", {"threadId": "thread-1", "turn": {"id": "turn-1"}}
    )
    assert server.active_turns == {"thread-1": "turn-1"}
    await server._handle_notification(
        "turn/completed",
        {"threadId": "thread-1", "turn": {"id": "turn-1", "status": "interrupted"}},
    )
    assert server.active_turns == {}


@pytest.mark.asyncio
async def test_stop_declines_pending_approval_before_disconnect(tmp_path: Path) -> None:
    server = CodexAppServer(
        command=("codex", "app-server"),
        repository_root=tmp_path,
        codex_home=tmp_path / ".codex",
        approval_timeout=10,
    )
    writer = _Writer()
    server.rpc.attach_writer(writer)
    await server.rpc.handle_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "item/commandExecution/requestApproval",
                "params": {
                    "threadId": "thread-1",
                    "turnId": "turn-1",
                    "itemId": "command-1",
                    "command": "uv run pytest",
                    "startedAtMs": 1,
                },
            }
        )
    )
    await _wait_until(lambda: bool(server.approvals.pending_for_thread("thread-1")))

    await server.stop()

    assert writer.messages[-1] == {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {"decision": "decline"},
    }
    assert server.approvals.pending_for_thread("thread-1") == []


def _python_app_server(script: str) -> tuple[str, ...]:
    return (sys.executable, "-u", "-c", textwrap.dedent(script))


async def _wait_until(predicate: Callable[[], bool], timeout: float = 2) -> None:
    async def poll() -> None:
        while not predicate():
            await asyncio.sleep(0.01)

    await asyncio.wait_for(poll(), timeout=timeout)


@pytest.mark.asyncio
async def test_unexpected_exit_fails_active_turn_and_next_request_can_recover(
    tmp_path: Path,
) -> None:
    crash_after_initialize = _python_app_server(
        """
        import json
        import sys
        import time

        request = json.loads(sys.stdin.readline())
        print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": {}}), flush=True)
        sys.stdin.readline()
        time.sleep(0.15)
        """
    )
    stable = _python_app_server(
        """
        import json
        import sys

        for line in sys.stdin:
            message = json.loads(line)
            if "id" not in message:
                continue
            result = {"data": []} if message.get("method") == "thread/list" else {}
            print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)
        """
    )
    server = CodexAppServer(
        command=crash_after_initialize,
        repository_root=tmp_path,
        codex_home=tmp_path / ".codex",
        request_timeout=1,
    )
    await server.start()
    assert server.initialized
    server.active_turns["thread-1"] = "turn-1"
    server.loaded_threads.add("thread-1")
    await _wait_until(lambda: server.process is None)

    assert server.active_turns == {}
    assert server.loaded_threads == set()
    _queue, events = server.events.subscribe("thread-1")
    assert events[-1].type == "attempt.failed"
    assert events[-1].payload["reason"] == "app_server_exited"

    server.command = stable
    await asyncio.gather(server.ensure_started(), server.ensure_started())
    assert server.initialized
    assert await server.rpc.request("thread/list", {}) == {"data": []}
    assert server.active_turns == {}
    await server.stop()


@pytest.mark.asyncio
async def test_initialize_error_is_not_overwritten_by_stop_reason(tmp_path: Path) -> None:
    rejects_initialize = _python_app_server(
        """
        import json
        import sys

        request = json.loads(sys.stdin.readline())
        print(json.dumps({
            "jsonrpc": "2.0",
            "id": request["id"],
            "error": {"code": -32000, "message": "original initialize boom"},
        }), flush=True)
        for _line in sys.stdin:
            pass
        """
    )
    server = CodexAppServer(
        command=rejects_initialize,
        repository_root=tmp_path,
        codex_home=tmp_path / ".codex",
        request_timeout=1,
    )
    await server.start()
    assert not server.initialized
    assert server.last_error == "original initialize boom"
