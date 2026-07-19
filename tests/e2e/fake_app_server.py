#!/usr/bin/env python3
"""Deterministic JSON-RPC app-server used by browser tests; never calls a model."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

THREAD_ID = "thread-e2e"
TURN_ID = "turn-e2e"
APPROVAL_ID = 9001
turns: list[dict[str, Any]] = []
pending_approval = False


def ensure_run_fixture() -> Path:
    run_dir = Path.cwd() / "runs" / "e2e-run"
    artifacts = run_dir / "artifacts"
    code = run_dir / "code"
    artifacts.mkdir(parents=True, exist_ok=True)
    code.mkdir(exist_ok=True)
    (run_dir / "config.json").write_text(
        json.dumps({"prompt": "browser fixture", "codes": ["AAPL.US"]}), encoding="utf-8"
    )
    (artifacts / "metrics.csv").write_text(
        "total_return,sharpe,max_drawdown,trade_count\n0.12,1.4,-0.03,2\n",
        encoding="utf-8",
    )
    (artifacts / "equity.csv").write_text(
        "time,equity\n2026-01-01,100000\n2026-01-02,112000\n", encoding="utf-8"
    )
    (artifacts / "trades.csv").write_text(
        "time,code,side,price,quantity\n2026-01-01,AAPL.US,buy,100,10\n",
        encoding="utf-8",
    )
    (code / "signal_engine.py").write_text(
        "class SignalEngine:\n    pass\n", encoding="utf-8"
    )
    return run_dir


def send(value: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(value, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def response(request_id: Any, result: dict[str, Any]) -> None:
    send({"jsonrpc": "2.0", "id": request_id, "result": result})


def notify(method: str, params: dict[str, Any]) -> None:
    send({"jsonrpc": "2.0", "method": method, "params": params})


def thread() -> dict[str, Any]:
    return {
        "id": THREAD_ID,
        "name": "Browser E2E",
        "status": "idle",
        "createdAt": 1_700_000_000,
        "updatedAt": 1_700_000_001,
        "turns": turns,
    }


def complete_turn(prompt: str, *, with_run: bool = False) -> None:
    answer = "Deterministic Codex response"
    tool_id = "tool-e2e"
    notify("turn/started", {"threadId": THREAD_ID, "turn": {"id": TURN_ID}})
    notify(
        "item/agentMessage/delta",
        {"threadId": THREAD_ID, "turnId": TURN_ID, "delta": "Deterministic "},
    )
    notify(
        "item/agentMessage/delta",
        {"threadId": THREAD_ID, "turnId": TURN_ID, "delta": "Codex response"},
    )
    item: dict[str, Any] = {
        "id": tool_id,
        "type": "mcpToolCall",
        "server": "codex_trading",
        "tool": "backtest" if with_run else "health",
        "arguments": {},
        "status": "completed",
        "durationMs": 12,
    }
    notify("item/started", {"threadId": THREAD_ID, "turnId": TURN_ID, "item": item})
    time.sleep(0.2)
    if with_run:
        run_dir = ensure_run_fixture()
        item["result"] = {
            "isError": False,
            "structuredContent": {
                "status": "ok",
                "exit_code": 0,
                "run_dir": str(run_dir),
                "metrics": {"total_return": 0.12, "sharpe": 1.4},
            },
        }
    else:
        item["result"] = {"structuredContent": {"status": "ok"}}
    notify("item/completed", {"threadId": THREAD_ID, "turnId": TURN_ID, "item": item})
    time.sleep(0.2)
    turns.append(
        {
            "id": TURN_ID,
            "startedAt": int(time.time()),
            "items": [
                {
                    "id": "user-e2e",
                    "type": "userMessage",
                    "content": [{"type": "text", "text": prompt}],
                },
                {"id": "assistant-e2e", "type": "agentMessage", "text": answer},
            ],
        }
    )
    notify(
        "turn/completed",
        {
            "threadId": THREAD_ID,
            "turn": {"id": TURN_ID, "status": "completed", "items": turns[-1]["items"]},
        },
    )


def handle(message: dict[str, Any]) -> None:
    global pending_approval
    if "method" not in message:
        if message.get("id") == APPROVAL_ID:
            pending_approval = False
            complete_turn("approval request")
        return
    method = message["method"]
    request_id = message.get("id")
    params = message.get("params") or {}
    if request_id is None:
        return
    if method == "initialize":
        response(request_id, {"userAgent": "fake-e2e"})
    elif method == "thread/list":
        response(request_id, {"data": [thread()] if turns else []})
    elif method in {"thread/start", "thread/resume"}:
        response(request_id, {"thread": thread()})
    elif method == "thread/name/set":
        response(request_id, {})
    elif method == "thread/read":
        response(request_id, {"thread": thread()})
    elif method == "thread/archive":
        response(request_id, {})
    elif method == "turn/start":
        prompt = str((params.get("input") or [{}])[0].get("text", ""))
        response(request_id, {"turn": {"id": TURN_ID}})
        # Let the browser establish its EventSource after the POST that starts a turn.
        time.sleep(0.15)
        if "approval" in prompt.lower():
            pending_approval = True
            notify("turn/started", {"threadId": THREAD_ID, "turn": {"id": TURN_ID}})
            send(
                {
                    "jsonrpc": "2.0",
                    "id": APPROVAL_ID,
                    "method": "item/commandExecution/requestApproval",
                    "params": {
                        "threadId": THREAD_ID,
                        "turnId": TURN_ID,
                        "command": ["echo", "safe-e2e"],
                        "cwd": str(Path.cwd()),
                        "reason": "Browser approval fixture",
                    },
                }
            )
        else:
            complete_turn(prompt, with_run="backtest" in prompt.lower())
    elif method == "turn/interrupt":
        response(request_id, {})
        notify(
            "turn/completed",
            {"threadId": THREAD_ID, "turn": {"id": TURN_ID, "status": "interrupted", "items": []}},
        )
    elif method == "turn/steer":
        response(request_id, {"turnId": TURN_ID})
    elif method == "account/read":
        response(request_id, {"account": {"type": "fake"}, "requiresOpenaiAuth": False})
    elif method == "mcpServerStatus/list":
        response(request_id, {"data": [{"name": "codex_trading", "status": "ready", "tools": {}}]})
    else:
        response(request_id, {})


for line in sys.stdin:
    try:
        handle(json.loads(line))
    except Exception as exc:
        sys.stderr.write(f"fake app-server error: {exc}\n")
        sys.stderr.flush()
