from __future__ import annotations

import asyncio
import json
import math
from collections import defaultdict, deque
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class WebEvent:
    id: int
    thread_id: str
    type: str
    payload: dict[str, Any]

    def encode_sse(self) -> str:
        data = json.dumps(self.payload, ensure_ascii=False, separators=(",", ":"))
        return f"id: {self.id}\nevent: {self.type}\ndata: {data}\n\n"


class EventHub:
    def __init__(self, capacity: int = 1_000) -> None:
        self._events: dict[str, deque[WebEvent]] = defaultdict(lambda: deque(maxlen=capacity))
        self._subscribers: dict[str, set[asyncio.Queue[WebEvent]]] = defaultdict(set)
        self._sequence = 0

    def publish(self, thread_id: str, event_type: str, payload: dict[str, Any]) -> WebEvent:
        self._sequence += 1
        event = WebEvent(self._sequence, thread_id, event_type, payload)
        self._events[thread_id].append(event)
        for queue in tuple(self._subscribers.get(thread_id, ())):
            with suppress(asyncio.QueueFull):
                queue.put_nowait(event)
        return event

    def subscribe(
        self,
        thread_id: str,
        after_id: int | None = None,
        *,
        active_only: bool = False,
    ) -> tuple[asyncio.Queue[WebEvent], list[WebEvent]]:
        queue: asyncio.Queue[WebEvent] = asyncio.Queue(maxsize=256)
        self._subscribers[thread_id].add(queue)
        events = list(self._events.get(thread_id, ()))
        if after_id is not None:
            replay = [event for event in events if event.id > after_id]
        elif active_only:
            replay = self._active_events(events)
        else:
            replay = events
        return queue, replay

    def unsubscribe(self, thread_id: str, queue: asyncio.Queue[WebEvent]) -> None:
        subscribers = self._subscribers.get(thread_id)
        if subscribers is not None:
            subscribers.discard(queue)
            if not subscribers:
                self._subscribers.pop(thread_id, None)

    @staticmethod
    def _active_events(events: list[WebEvent]) -> list[WebEvent]:
        terminal = {"attempt.completed", "attempt.failed"}
        last_terminal = max(
            (index for index, event in enumerate(events) if event.type in terminal),
            default=-1,
        )
        candidate = events[last_terminal + 1 :]
        for index, event in enumerate(candidate):
            if event.type in {"attempt.created", "attempt.started"}:
                return candidate[index:]
        return []


def _tool_details(item: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    item_type = item.get("type")
    if item_type == "mcpToolCall":
        return str(item.get("tool", "mcp")), dict(item.get("arguments") or {})
    if item_type == "dynamicToolCall":
        return str(item.get("tool", "tool")), dict(item.get("arguments") or {})
    if item_type == "commandExecution":
        return "command_execution", {"command": str(item.get("command", ""))}
    if item_type == "fileChange":
        return "file_change", {"changes": item.get("changes", [])}
    if item_type == "webSearch":
        return "web_search", {"query": str(item.get("query", ""))}
    if item_type == "collabAgentToolCall":
        return str(item.get("tool", "collaboration")), {
            "prompt": str(item.get("prompt") or ""),
            "receivers": item.get("receiverThreadIds") or [],
        }
    if item_type == "subAgentActivity":
        return "subagent_activity", {
            "agent": str(item.get("agentPath", "")),
            "kind": str(item.get("kind", "")),
        }
    if item_type == "imageView":
        return "image_view", {"path": str(item.get("path", ""))}
    if item_type == "sleep":
        return "sleep", {"duration_ms": item.get("durationMs", 0)}
    if item_type == "imageGeneration":
        return "image_generation", {"prompt": str(item.get("revisedPrompt") or "")}
    return None


def _preview(item: dict[str, Any]) -> str:
    for key in ("result", "aggregatedOutput", "error", "text", "savedPath"):
        value = item.get(key)
        if value not in (None, ""):
            if isinstance(value, str):
                return value[:4_000]
            return json.dumps(value, ensure_ascii=False, default=str)[:4_000]
    return ""


def _mcp_result_payload(item: dict[str, Any]) -> dict[str, Any] | None:
    result = item.get("result")
    if not isinstance(result, dict):
        return None
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        return structured
    content = result.get("content")
    if not isinstance(content, list):
        return None
    for part in content:
        if not isinstance(part, dict) or part.get("type") != "text":
            continue
        text = part.get("text")
        if not isinstance(text, str) or len(text) > 1_000_000:
            continue
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            return payload
    return None


def _backtest_result(item: dict[str, Any], runs_root: Path | None) -> dict[str, Any] | None:
    """Extract only the registered backtest tool's proven persisted-run contract."""
    if (
        runs_root is None
        or item.get("type") != "mcpToolCall"
        or item.get("server") != "codex_trading"
        or item.get("tool") != "backtest"
        or item.get("status") != "completed"
    ):
        return None
    result = item.get("result")
    if not isinstance(result, dict) or result.get("isError") is True:
        return None
    payload = _mcp_result_payload(item)
    if (
        not payload
        or payload.get("status") != "ok"
        or payload.get("exit_code") != 0
        or not isinstance(payload.get("run_dir"), str)
        or not isinstance(payload.get("metrics"), dict)
    ):
        return None
    root = runs_root.expanduser().resolve()
    raw = Path(payload["run_dir"]).expanduser()
    resolved = raw.resolve() if raw.is_absolute() else (root.parent / raw).resolve()
    if resolved.parent != root or not resolved.is_dir():
        return None
    metrics_file = (resolved / "artifacts" / "metrics.csv").resolve()
    if not metrics_file.is_relative_to(resolved) or not metrics_file.is_file():
        return None
    metrics: dict[str, float | int] = {}
    for key, value in payload["metrics"].items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        if math.isfinite(float(value)):
            metrics[str(key)] = value
    if not metrics:
        return None
    return {"run_id": resolved.name, "metrics": metrics}


class CodexEventAdapter:
    """Translate versioned Codex notifications into the stable browser event shape."""

    def __init__(self, hub: EventHub, runs_root: Path | None = None) -> None:
        self.hub = hub
        self.runs_root = runs_root
        self._answer_text: dict[tuple[str, str], str] = {}
        self._tools: dict[tuple[str, str], tuple[str, int | None]] = {}
        self._backtests: dict[tuple[str, str], dict[str, Any]] = {}

    async def handle(self, method: str, params: dict[str, Any]) -> None:
        thread_id = params.get("threadId")
        if not isinstance(thread_id, str) or not thread_id:
            return
        if method == "turn/started":
            turn = params.get("turn") or {}
            self.hub.publish(thread_id, "attempt.started", {"attempt_id": turn.get("id")})
        elif method == "item/agentMessage/delta":
            delta = str(params.get("delta", ""))
            turn_id = str(params.get("turnId", ""))
            key = (thread_id, turn_id)
            self._answer_text[key] = self._answer_text.get(key, "") + delta
            self.hub.publish(thread_id, "text_delta", {"delta": delta})
        elif method in {
            "item/reasoning/textDelta",
            "item/reasoning/summaryTextDelta",
            "item/plan/delta",
        }:
            self.hub.publish(thread_id, "reasoning_delta", {"delta": params.get("delta", "")})
        elif method == "item/started":
            item = params.get("item") or {}
            if item.get("type") == "contextCompaction":
                self.hub.publish(
                    thread_id,
                    "compact",
                    {"id": str(item.get("id", "")), "status": "started"},
                )
                return
            details = _tool_details(item)
            if details:
                tool, arguments = details
                item_id = str(item.get("id", ""))
                self._tools[(thread_id, item_id)] = (tool, params.get("startedAtMs"))
                self.hub.publish(
                    thread_id,
                    "tool_call",
                    {"id": item_id, "tool": tool, "arguments": arguments},
                )
        elif method == "item/completed":
            item = params.get("item") or {}
            details = _tool_details(item)
            if details:
                tool, _ = details
                item_id = str(item.get("id", ""))
                tracked = self._tools.pop((thread_id, item_id), None)
                status = str(item.get("status", "completed"))
                elapsed_ms = item.get("durationMs", 0) or 0
                if not elapsed_ms and tracked and isinstance(tracked[1], int):
                    elapsed_ms = max(0, int(params.get("completedAtMs", 0)) - tracked[1])
                backtest = _backtest_result(item, self.runs_root)
                turn_id = str(params.get("turnId", ""))
                if backtest and turn_id:
                    self._backtests[(thread_id, turn_id)] = backtest
                result_payload = {
                    "id": item_id,
                    "tool": tool,
                    "status": "error" if status in {"failed", "declined"} else "ok",
                    "preview": _preview(item),
                    "elapsed_ms": elapsed_ms,
                }
                if backtest:
                    result_payload.update(backtest)
                self.hub.publish(
                    thread_id,
                    "tool_result",
                    result_payload,
                )
        elif method == "item/mcpToolCall/progress":
            item_id = str(params.get("itemId", ""))
            tracked = self._tools.get((thread_id, item_id))
            self.hub.publish(
                thread_id,
                "tool_progress",
                {
                    "id": item_id,
                    "tool": tracked[0] if tracked else "mcp_tool",
                    "message": str(params.get("message", ""))[:4_000],
                },
            )
        elif method in {
            "item/commandExecution/outputDelta",
            "item/fileChange/outputDelta",
            "item/fileChange/patchUpdated",
        }:
            item_id = str(params.get("itemId", ""))
            tracked = self._tools.get((thread_id, item_id))
            changes = params.get("changes")
            message = params.get("delta")
            if not message and isinstance(changes, list):
                message = f"Prepared {len(changes)} file change(s)"
            message = message or "Working…"
            self.hub.publish(
                thread_id,
                "tool_progress",
                {
                    "id": item_id,
                    "tool": tracked[0] if tracked else "tool",
                    "message": str(message)[-4_000:],
                },
            )
        elif method == "turn/completed":
            turn = params.get("turn") or {}
            status = str(turn.get("status", "completed"))
            turn_id = str(turn.get("id", ""))
            backtest = self._backtests.pop((thread_id, turn_id), None)
            for key in [key for key in self._tools if key[0] == thread_id]:
                self._tools.pop(key, None)
            if status != "completed":
                self._answer_text.pop((thread_id, turn_id), None)
                if status == "interrupted":
                    error = "Turn interrupted"
                else:
                    error = _preview(turn) or f"Turn ended with status {status}"
                self.hub.publish(
                    thread_id,
                    "attempt.failed",
                    {
                        "attempt_id": turn.get("id"),
                        "error": error,
                        "status": status,
                    },
                )
            else:
                summary = ""
                for item in reversed(turn.get("items") or []):
                    if item.get("type") == "agentMessage":
                        summary = str(item.get("text", ""))
                        break
                if not summary:
                    summary = self._answer_text.get((thread_id, turn_id), "")
                self._answer_text.pop((thread_id, turn_id), None)
                self.hub.publish(
                    thread_id,
                    "attempt.completed",
                    {
                        "attempt_id": turn.get("id"),
                        "summary": summary,
                        "completed_at": datetime.now(UTC).isoformat(),
                        **(backtest or {}),
                    },
                )
        elif method == "error" and not params.get("willRetry", False):
            error = params.get("error") or params.get("message") or "Codex error"
            self.hub.publish(thread_id, "attempt.failed", {"error": str(error)})
