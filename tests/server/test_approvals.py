from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from codex_trading.server.codex.approvals import (
    ApprovalAlreadyDecided,
    ApprovalBroker,
    ApprovalExpired,
    ApprovalNotFound,
)
from codex_trading.server.codex.events import EventHub


async def _pending_id(broker: ApprovalBroker, thread_id: str) -> str:
    for _ in range(20):
        pending = broker.pending_for_thread(thread_id)
        if pending:
            return pending[0]["approval_id"]
        await asyncio.sleep(0)
    raise AssertionError("approval was not registered")


@pytest.mark.asyncio
async def test_command_approval_accepts_once_and_sanitizes_payload(tmp_path: Path) -> None:
    hub = EventHub()
    broker = ApprovalBroker(hub, tmp_path, timeout_seconds=1)
    task = asyncio.create_task(
        broker.request(
            7,
            "item/commandExecution/requestApproval",
            {
                "threadId": "t1",
                "turnId": "turn-1",
                "itemId": "item-1",
                "command": "uv run pytest",
                "cwd": str(tmp_path),
                "reason": "run tests",
                "environment": {"OPENAI_API_KEY": "must-not-leak"},
                "startedAtMs": 1,
            },
        )
    )
    approval_id = await _pending_id(broker, "t1")
    public = broker.pending_for_thread("t1")[0]
    assert public["details"] == {
        "reason": "run tests",
        "command": "uv run pytest",
        "cwd": ".",
        "item_id": "item-1",
    }
    assert "must-not-leak" not in str(public)
    assert broker.decide("t1", approval_id, "accept")["status"] == "accept"
    assert await task == {"decision": "accept"}
    with pytest.raises(ApprovalAlreadyDecided):
        broker.decide("t1", approval_id, "decline")
    with pytest.raises(ApprovalNotFound):
        broker.decide("other-thread", approval_id, "decline")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("command", "secret", "visible"),
    [
        (
            "curl -H 'Authorization: Bearer bearer-secret-123' https://api.example.test/v1",
            "bearer-secret-123",
            "https://api.example.test/v1",
        ),
        (
            "curl -H 'Authorization: Basic dXNlcjpwYXNzd29yZA==' https://api.example.test",
            "dXNlcjpwYXNzd29yZA==",
            "Authorization: Basic",
        ),
        (
            "OPENAI_API_KEY=sk-live-secret python research.py",
            "sk-live-secret",
            "python research.py",
        ),
        ("MY_ACCESS_TOKEN=token-value uv run worker", "token-value", "uv run worker"),
        ("DB_PASSWORD='correct horse' psql", "correct horse", "DB_PASSWORD="),
        ("client --api-key cli-secret quote AAPL", "cli-secret", "quote AAPL"),
        ("client --token=cli-token status", "cli-token", "--token="),
        ("client --password 'cli password' status", "cli password", "status"),
        (
            "curl https://alice:url-password@example.test/private",
            "url-password",
            "example.test/private",
        ),
        (
            "client --credential Abcdefghijklmnopqrstuvwxyz0123456789AB status",
            "Abcdefghijklmnopqrstuvwxyz0123456789AB",
            "--credential",
        ),
        (
            "client eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.signature123 status",
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.signature123",
            "status",
        ),
    ],
)
async def test_approval_redacts_secrets_from_pending_and_sse(
    tmp_path: Path, command: str, secret: str, visible: str
) -> None:
    hub = EventHub()
    broker = ApprovalBroker(hub, tmp_path, timeout_seconds=1)
    task = asyncio.create_task(
        broker.request(
            7,
            "item/commandExecution/requestApproval",
            {
                "threadId": "t1",
                "turnId": "turn-1",
                "itemId": "item-1",
                "command": command,
                "reason": "Credential PASSWORD=reason-secret is required",
                "startedAtMs": 1,
            },
        )
    )
    approval_id = await _pending_id(broker, "t1")
    public = broker.pending_for_thread("t1")[0]
    _queue, events = hub.subscribe("t1")

    assert secret not in str(public)
    assert secret not in str(events[-1].payload)
    assert visible in public["details"]["command"]
    assert "[REDACTED]" in public["details"]["command"]
    assert "reason-secret" not in public["details"]["reason"]
    assert public["details"]["reason"] == "Credential PASSWORD=[REDACTED] is required"

    broker.decide("t1", approval_id, "decline")
    assert await task == {"decision": "decline"}


@pytest.mark.asyncio
async def test_approval_keeps_ordinary_command_readable(tmp_path: Path) -> None:
    broker = ApprovalBroker(EventHub(), tmp_path, timeout_seconds=1)
    task = asyncio.create_task(
        broker.request(
            7,
            "item/commandExecution/requestApproval",
            {
                "threadId": "t1",
                "turnId": "turn-1",
                "itemId": "item-1",
                "command": "uv run pytest tests/server -q",
                "reason": "Run the server regression suite",
                "startedAtMs": 1,
            },
        )
    )
    approval_id = await _pending_id(broker, "t1")
    details = broker.pending_for_thread("t1")[0]["details"]
    assert details["command"] == "uv run pytest tests/server -q"
    assert details["reason"] == "Run the server regression suite"
    broker.decide("t1", approval_id, "decline")
    await task


@pytest.mark.asyncio
async def test_legacy_approval_decline_uses_schema_decision(tmp_path: Path) -> None:
    broker = ApprovalBroker(EventHub(), tmp_path, timeout_seconds=1)
    task = asyncio.create_task(
        broker.request(
            "legacy-1",
            "execCommandApproval",
            {
                "conversationId": "t1",
                "callId": "call-1",
                "command": ["python", "script.py"],
                "cwd": str(tmp_path),
                "parsedCmd": [],
            },
        )
    )
    approval_id = await _pending_id(broker, "t1")
    broker.decide("t1", approval_id, "decline")
    assert await task == {"decision": "denied"}


@pytest.mark.asyncio
async def test_approval_timeout_and_disconnect_are_fail_closed(tmp_path: Path) -> None:
    broker = ApprovalBroker(EventHub(), tmp_path, timeout_seconds=0.01)
    timed_out = asyncio.create_task(
        broker.request(
            1,
            "item/fileChange/requestApproval",
            {"threadId": "t1", "turnId": "turn-1", "itemId": "i1", "startedAtMs": 1},
        )
    )
    expired_id = await _pending_id(broker, "t1")
    assert await timed_out == {"decision": "decline"}
    with pytest.raises(ApprovalExpired):
        broker.decide("t1", expired_id, "accept")

    broker.timeout_seconds = 10
    disconnected = asyncio.create_task(
        broker.request(
            2,
            "item/fileChange/requestApproval",
            {"threadId": "t2", "turnId": "turn-2", "itemId": "i2", "startedAtMs": 1},
        )
    )
    disconnected_id = await _pending_id(broker, "t2")
    broker.fail_all("transport disconnected")
    assert await disconnected == {"decision": "decline"}
    with pytest.raises(ApprovalExpired):
        broker.decide("t2", disconnected_id, "accept")
