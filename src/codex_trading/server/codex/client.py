from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from .process import CodexAppServer


def _iso_timestamp(value: Any) -> str:
    try:
        return datetime.fromtimestamp(int(value), tz=UTC).isoformat()
    except (TypeError, ValueError, OSError):
        return datetime.now(UTC).isoformat()


def _thread_status(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict) and value:
        return str(next(iter(value)))
    return "idle"


class CodexClient:
    """Domain-neutral facade over the official app-server thread/turn APIs."""

    def __init__(self, app_server: CodexAppServer) -> None:
        self.app_server = app_server

    async def list_threads(self) -> list[dict[str, Any]]:
        result = await self.app_server.rpc.request(
            "thread/list",
            {"cwd": str(self.app_server.repository_root), "limit": 100, "sortKey": "updated_at"},
        )
        threads = result.get("data", []) if isinstance(result, dict) else []
        return [self._session(thread) for thread in threads]

    async def start_thread(self, title: str = "") -> dict[str, Any]:
        result = await self.app_server.rpc.request(
            "thread/start", {"cwd": str(self.app_server.repository_root)}
        )
        thread = result.get("thread", {})
        thread_id = str(thread.get("id", ""))
        if thread_id:
            self.app_server.loaded_threads.add(thread_id)
        if title and thread_id:
            await self.set_thread_name(thread_id, title)
            thread["name"] = title
        return self._session(thread)

    async def set_thread_name(self, thread_id: str, name: str) -> None:
        await self.app_server.rpc.request("thread/name/set", {"threadId": thread_id, "name": name})

    async def archive_thread(self, thread_id: str) -> None:
        await self.app_server.rpc.request("thread/archive", {"threadId": thread_id})
        self.app_server.loaded_threads.discard(thread_id)

    async def read_messages(self, thread_id: str) -> list[dict[str, Any]]:
        result = await self.app_server.rpc.request(
            "thread/read", {"threadId": thread_id, "includeTurns": True}
        )
        thread = result.get("thread", {})
        messages: list[dict[str, Any]] = []
        for turn in thread.get("turns", []):
            created = _iso_timestamp(turn.get("startedAt") or thread.get("createdAt"))
            for item in turn.get("items", []):
                item_type = item.get("type")
                content = ""
                role = ""
                if item_type == "userMessage":
                    role = "user"
                    content = "\n".join(
                        str(part.get("text", ""))
                        for part in item.get("content", [])
                        if part.get("type") == "text"
                    )
                elif item_type == "agentMessage":
                    role = "assistant"
                    content = str(item.get("text", ""))
                if role:
                    messages.append(
                        {
                            "message_id": str(item.get("id") or uuid4()),
                            "session_id": thread_id,
                            "role": role,
                            "content": content,
                            "created_at": created,
                            "linked_attempt_id": str(turn.get("id", "")),
                        }
                    )
        return messages

    async def start_turn(self, thread_id: str, content: str) -> tuple[str, str]:
        if thread_id not in self.app_server.loaded_threads:
            await self.app_server.rpc.request(
                "thread/resume",
                {"threadId": thread_id, "cwd": str(self.app_server.repository_root)},
            )
            self.app_server.loaded_threads.add(thread_id)
        message_id = str(uuid4())
        result = await self.app_server.rpc.request(
            "turn/start",
            {
                "threadId": thread_id,
                "input": [{"type": "text", "text": content}],
                "clientUserMessageId": message_id,
            },
        )
        turn = result.get("turn", {})
        turn_id = str(turn.get("id", ""))
        if turn_id:
            self.app_server.active_turns[thread_id] = turn_id
        return message_id, turn_id

    async def interrupt_turn(self, thread_id: str) -> bool:
        turn_id = self.app_server.active_turns.get(thread_id)
        if not turn_id:
            return False
        await self.app_server.rpc.request(
            "turn/interrupt", {"threadId": thread_id, "turnId": turn_id}
        )
        return True

    async def steer_turn(self, thread_id: str, content: str) -> tuple[str, str]:
        turn_id = self.app_server.active_turns.get(thread_id)
        if not turn_id:
            raise RuntimeError("Thread has no active turn to steer")
        message_id = str(uuid4())
        result = await self.app_server.rpc.request(
            "turn/steer",
            {
                "threadId": thread_id,
                "expectedTurnId": turn_id,
                "input": [{"type": "text", "text": content}],
                "clientUserMessageId": message_id,
            },
        )
        return message_id, str(result.get("turnId") or turn_id)

    @staticmethod
    def _session(thread: dict[str, Any]) -> dict[str, Any]:
        thread_id = str(thread.get("id", ""))
        return {
            "session_id": thread_id,
            "title": thread.get("name") or thread.get("preview") or thread_id[:16],
            "status": _thread_status(thread.get("status")),
            "created_at": _iso_timestamp(thread.get("createdAt")),
            "updated_at": _iso_timestamp(thread.get("updatedAt")),
        }
