from __future__ import annotations

import json
from pathlib import Path

import pytest

from codex_trading.server.codex.events import CodexEventAdapter, EventHub


@pytest.mark.asyncio
async def test_codex_notifications_translate_to_vibe_stream_contract() -> None:
    hub = EventHub(capacity=20)
    adapter = CodexEventAdapter(hub)

    await adapter.handle("turn/started", {"threadId": "t1", "turn": {"id": "turn-1"}})
    await adapter.handle(
        "item/agentMessage/delta",
        {"threadId": "t1", "turnId": "turn-1", "itemId": "a1", "delta": "hello"},
    )
    await adapter.handle(
        "item/started",
        {
            "threadId": "t1",
            "turnId": "turn-1",
            "item": {
                "id": "tool-1",
                "type": "mcpToolCall",
                "server": "codex_trading",
                "tool": "get_market_data",
                "arguments": {"symbol": "AAPL"},
                "status": "inProgress",
            },
        },
    )
    await adapter.handle(
        "item/completed",
        {
            "threadId": "t1",
            "turnId": "turn-1",
            "item": {
                "id": "tool-1",
                "type": "mcpToolCall",
                "server": "codex_trading",
                "tool": "get_market_data",
                "arguments": {"symbol": "AAPL"},
                "status": "completed",
                "result": {"content": [{"type": "text", "text": "ok"}]},
                "durationMs": 12,
            },
        },
    )
    await adapter.handle(
        "turn/completed",
        {
            "threadId": "t1",
            "turn": {
                "id": "turn-1",
                "status": "completed",
                "items": [{"id": "a1", "type": "agentMessage", "text": "hello"}],
            },
        },
    )

    _queue, replay = hub.subscribe("t1")
    assert [event.type for event in replay] == [
        "attempt.started",
        "text_delta",
        "tool_call",
        "tool_result",
        "attempt.completed",
    ]
    assert replay[2].payload["tool"] == "get_market_data"
    assert replay[2].payload["id"] == "tool-1"
    assert replay[3].payload["id"] == "tool-1"
    assert replay[-1].payload["summary"] == "hello"


@pytest.mark.asyncio
async def test_tool_progress_preserves_stable_item_id() -> None:
    hub = EventHub(capacity=20)
    adapter = CodexEventAdapter(hub)
    await adapter.handle(
        "item/started",
        {
            "threadId": "t1",
            "turnId": "turn-1",
            "startedAtMs": 100,
            "item": {
                "id": "command-1",
                "type": "commandExecution",
                "command": "uv run pytest",
                "status": "inProgress",
            },
        },
    )
    await adapter.handle(
        "item/commandExecution/outputDelta",
        {"threadId": "t1", "turnId": "turn-1", "itemId": "command-1", "delta": "ok"},
    )
    await adapter.handle(
        "item/completed",
        {
            "threadId": "t1",
            "turnId": "turn-1",
            "completedAtMs": 350,
            "item": {
                "id": "command-1",
                "type": "commandExecution",
                "command": "uv run pytest",
                "status": "completed",
                "aggregatedOutput": "ok",
            },
        },
    )

    _queue, replay = hub.subscribe("t1")
    assert [event.type for event in replay] == ["tool_call", "tool_progress", "tool_result"]
    assert {event.payload["id"] for event in replay} == {"command-1"}
    assert replay[-1].payload["elapsed_ms"] == 250


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("item", "tool"),
    [
        (
            {
                "id": "collab-1",
                "type": "collabAgentToolCall",
                "tool": "spawnAgent",
                "prompt": "analyze risk",
                "receiverThreadIds": ["child-1"],
                "status": "inProgress",
            },
            "spawnAgent",
        ),
        (
            {
                "id": "subagent-1",
                "type": "subAgentActivity",
                "agentPath": "/root/risk",
                "agentThreadId": "child-1",
                "kind": "waiting",
            },
            "subagent_activity",
        ),
        ({"id": "image-1", "type": "imageView", "path": "chart.png"}, "image_view"),
        ({"id": "sleep-1", "type": "sleep", "durationMs": 1000}, "sleep"),
        (
            {
                "id": "generate-1",
                "type": "imageGeneration",
                "result": "",
                "status": "inProgress",
                "revisedPrompt": "a chart",
            },
            "image_generation",
        ),
    ],
)
async def test_other_codex_tool_items_enter_timeline(item: dict[str, object], tool: str) -> None:
    hub = EventHub(capacity=20)
    adapter = CodexEventAdapter(hub)
    await adapter.handle(
        "item/started",
        {"threadId": "t1", "turnId": "turn-1", "startedAtMs": 1, "item": item},
    )
    _queue, replay = hub.subscribe("t1")
    assert replay[-1].type == "tool_call"
    assert replay[-1].payload["id"] == item["id"]
    assert replay[-1].payload["tool"] == tool


@pytest.mark.asyncio
async def test_context_compaction_maps_to_compact_event() -> None:
    hub = EventHub(capacity=20)
    adapter = CodexEventAdapter(hub)
    await adapter.handle(
        "item/started",
        {
            "threadId": "t1",
            "turnId": "turn-1",
            "startedAtMs": 1,
            "item": {"id": "compact-1", "type": "contextCompaction"},
        },
    )
    _queue, replay = hub.subscribe("t1")
    assert replay[-1].type == "compact"
    assert replay[-1].payload == {"id": "compact-1", "status": "started"}


def _persisted_run(root: Path, run_id: str) -> Path:
    run = root / run_id
    artifacts = run / "artifacts"
    artifacts.mkdir(parents=True)
    (artifacts / "metrics.csv").write_text("sharpe\n1.25\n", encoding="utf-8")
    return run


@pytest.mark.asyncio
async def test_backtest_mcp_result_is_bound_to_its_exact_turn(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    run = _persisted_run(runs, "run-1")
    hub = EventHub(capacity=20)
    adapter = CodexEventAdapter(hub, runs)
    contract = {
        "status": "ok",
        "exit_code": 0,
        "run_dir": str(run),
        "metrics": {
            "sharpe": 1.25,
            "trade_count": 3,
            "by_symbol": {"AAPL": {}},
            "not_a_number": float("nan"),
            "infinite": float("inf"),
        },
    }
    await adapter.handle(
        "item/completed",
        {
            "threadId": "t1",
            "turnId": "turn-1",
            "completedAtMs": 10,
            "item": {
                "id": "backtest-1",
                "type": "mcpToolCall",
                "server": "codex_trading",
                "tool": "backtest",
                "arguments": {"run_dir": "runs/run-1"},
                "status": "completed",
                "result": {"content": [{"type": "text", "text": json.dumps(contract)}]},
            },
        },
    )
    await adapter.handle(
        "turn/completed",
        {
            "threadId": "t1",
            "turn": {"id": "turn-1", "status": "completed", "items": []},
        },
    )
    _queue, replay = hub.subscribe("t1")
    tool_result = next(event for event in replay if event.type == "tool_result")
    completed = replay[-1]
    assert tool_result.payload["run_id"] == "run-1"
    assert tool_result.payload["metrics"] == {"sharpe": 1.25, "trade_count": 3}
    assert completed.type == "attempt.completed"
    assert completed.payload["run_id"] == "run-1"
    assert completed.payload["metrics"]["sharpe"] == 1.25


@pytest.mark.asyncio
async def test_failed_backtest_item_never_associates_a_run(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    run = _persisted_run(runs, "run-1")
    hub = EventHub(capacity=20)
    adapter = CodexEventAdapter(hub, runs)
    contract = {
        "status": "ok",
        "exit_code": 0,
        "run_dir": str(run),
        "metrics": {"sharpe": 1.25},
    }
    await adapter.handle(
        "item/completed",
        {
            "threadId": "t1",
            "turnId": "turn-1",
            "item": {
                "id": "backtest-1",
                "type": "mcpToolCall",
                "server": "codex_trading",
                "tool": "backtest",
                "status": "failed",
                "result": {
                    "isError": True,
                    "content": [{"type": "text", "text": json.dumps(contract)}],
                },
            },
        },
    )
    await adapter.handle(
        "turn/completed",
        {"threadId": "t1", "turn": {"id": "turn-1", "status": "completed", "items": []}},
    )
    _queue, replay = hub.subscribe("t1")
    assert "run_id" not in replay[-2].payload
    assert "run_id" not in replay[-1].payload


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["factor_analysis", "get_market_data"])
async def test_unrelated_mcp_result_never_creates_run_binding(tmp_path: Path, tool: str) -> None:
    runs = tmp_path / "runs"
    run = _persisted_run(runs, "run-1")
    hub = EventHub(capacity=20)
    adapter = CodexEventAdapter(hub, runs)
    await adapter.handle(
        "item/completed",
        {
            "threadId": "t1",
            "turnId": "turn-1",
            "item": {
                "id": "tool-1",
                "type": "mcpToolCall",
                "tool": tool,
                "status": "completed",
                "result": {
                    "structuredContent": {
                        "status": "ok",
                        "exit_code": 0,
                        "run_dir": str(run),
                        "metrics": {"sharpe": 9.9},
                    }
                },
            },
        },
    )
    await adapter.handle(
        "turn/completed",
        {"threadId": "t1", "turn": {"id": "turn-1", "status": "completed"}},
    )
    _queue, replay = hub.subscribe("t1")
    assert all("run_id" not in event.payload for event in replay)


@pytest.mark.asyncio
async def test_same_named_backtest_from_other_mcp_server_is_not_bound(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    run = _persisted_run(runs, "run-1")
    hub = EventHub(capacity=20)
    adapter = CodexEventAdapter(hub, runs)
    await adapter.handle(
        "item/completed",
        {
            "threadId": "t1",
            "turnId": "turn-1",
            "item": {
                "id": "backtest-1",
                "type": "mcpToolCall",
                "server": "untrusted_server",
                "tool": "backtest",
                "status": "completed",
                "result": {
                    "structuredContent": {
                        "status": "ok",
                        "exit_code": 0,
                        "run_dir": str(run),
                        "metrics": {"sharpe": 9.9},
                    }
                },
            },
        },
    )
    _queue, replay = hub.subscribe("t1")
    assert "run_id" not in replay[-1].payload


@pytest.mark.asyncio
async def test_backtest_result_outside_runs_root_is_not_bound(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    runs.mkdir()
    external = _persisted_run(tmp_path / "external", "run-1")
    hub = EventHub(capacity=20)
    adapter = CodexEventAdapter(hub, runs)
    await adapter.handle(
        "item/completed",
        {
            "threadId": "t1",
            "turnId": "turn-1",
            "item": {
                "id": "backtest-1",
                "type": "mcpToolCall",
                "server": "codex_trading",
                "tool": "backtest",
                "status": "completed",
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(
                                {
                                    "status": "ok",
                                    "exit_code": 0,
                                    "run_dir": str(external),
                                    "metrics": {"sharpe": 1.0},
                                }
                            ),
                        }
                    ]
                },
            },
        },
    )
    _queue, replay = hub.subscribe("t1")
    assert "run_id" not in replay[-1].payload


def test_event_hub_replays_only_after_last_event_id() -> None:
    hub = EventHub(capacity=3)
    first = hub.publish("t1", "text_delta", {"delta": "a"})
    second = hub.publish("t1", "text_delta", {"delta": "b"})
    _queue, replay = hub.subscribe("t1", after_id=first.id)
    assert replay == [second]
    assert "event: text_delta" in second.encode_sse()


def test_active_replay_excludes_completed_turns() -> None:
    hub = EventHub(capacity=20)
    hub.publish("t1", "attempt.started", {"attempt_id": "old"})
    hub.publish("t1", "text_delta", {"delta": "old"})
    hub.publish("t1", "attempt.completed", {"attempt_id": "old"})
    _queue, replay = hub.subscribe("t1", active_only=True)
    assert replay == []

    started = hub.publish("t1", "attempt.started", {"attempt_id": "new"})
    delta = hub.publish("t1", "text_delta", {"delta": "new"})
    _queue, replay = hub.subscribe("t1", active_only=True)
    assert replay == [started, delta]


@pytest.mark.asyncio
async def test_interrupted_turn_is_terminal_and_never_reported_completed() -> None:
    hub = EventHub(capacity=20)
    adapter = CodexEventAdapter(hub)
    await adapter.handle("turn/started", {"threadId": "t1", "turn": {"id": "turn-1"}})
    await adapter.handle(
        "item/agentMessage/delta",
        {"threadId": "t1", "turnId": "turn-1", "itemId": "a1", "delta": "partial"},
    )
    await adapter.handle(
        "turn/completed",
        {
            "threadId": "t1",
            "turn": {"id": "turn-1", "status": "interrupted", "items": []},
        },
    )
    _queue, all_events = hub.subscribe("t1")
    assert all_events[-1].type == "attempt.failed"
    assert all_events[-1].payload["status"] == "interrupted"
    assert not any(event.type == "attempt.completed" for event in all_events)
    _queue, active = hub.subscribe("t1", active_only=True)
    assert active == []
