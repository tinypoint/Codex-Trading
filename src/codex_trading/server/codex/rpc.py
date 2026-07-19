from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any


class RpcError(RuntimeError):
    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.data = data


class RpcDisconnected(RuntimeError):
    pass


NotificationHandler = Callable[[str, dict[str, Any]], Awaitable[None]]
ServerRequestHandler = Callable[[Any, str, dict[str, Any]], Awaitable[dict[str, Any]]]


@dataclass(slots=True)
class RpcStatus:
    running: bool = False
    initialized: bool = False
    last_error: str | None = None


class JsonRpcClient:
    """Small JSON-RPC 2.0 client for app-server's JSONL stdio transport."""

    def __init__(
        self,
        notification_handler: NotificationHandler,
        server_request_handler: ServerRequestHandler,
        *,
        request_timeout: float = 30.0,
    ) -> None:
        self._notification_handler = notification_handler
        self._server_request_handler = server_request_handler
        self._request_timeout = request_timeout
        self._writer: asyncio.StreamWriter | Any | None = None
        self._pending: dict[int, asyncio.Future[Any]] = {}
        self._server_request_tasks: set[asyncio.Task[None]] = set()
        self._next_id = 1
        self._write_lock = asyncio.Lock()
        self.status = RpcStatus()

    def attach_writer(self, writer: asyncio.StreamWriter | Any) -> None:
        self._writer = writer
        self.status.running = True

    async def request(self, method: str, params: dict[str, Any] | None = None) -> Any:
        if self._writer is None:
            raise RpcDisconnected("Codex app-server is not running")
        request_id = self._next_id
        self._next_id += 1
        future = asyncio.get_running_loop().create_future()
        self._pending[request_id] = future
        try:
            await self._write(
                {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}
            )
            return await asyncio.wait_for(future, timeout=self._request_timeout)
        finally:
            self._pending.pop(request_id, None)

    async def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        await self._write({"jsonrpc": "2.0", "method": method, "params": params or {}})

    async def _write(self, message: dict[str, Any]) -> None:
        if self._writer is None:
            raise RpcDisconnected("Codex app-server is not running")
        payload = (json.dumps(message, separators=(",", ":"), ensure_ascii=False) + "\n").encode()
        async with self._write_lock:
            self._writer.write(payload)
            await self._writer.drain()

    async def handle_line(self, line: bytes | str) -> None:
        try:
            message = json.loads(line)
        except (json.JSONDecodeError, TypeError) as exc:
            raise RpcError(-32700, "Invalid JSON from Codex app-server") from exc
        if not isinstance(message, dict):
            raise RpcError(-32600, "Invalid JSON-RPC message from Codex app-server")
        if "id" in message and ("result" in message or "error" in message):
            self._handle_response(message)
            return
        method = message.get("method")
        if not isinstance(method, str):
            raise RpcError(-32600, "JSON-RPC message has no method")
        params = message.get("params")
        if not isinstance(params, dict):
            params = {}
        if "id" in message:
            task = asyncio.create_task(
                self._handle_server_request(message["id"], method, params),
                name=f"codex-server-request-{message['id']}",
            )
            self._server_request_tasks.add(task)
            task.add_done_callback(self._server_request_tasks.discard)
        else:
            await self._notification_handler(method, params)

    def _handle_response(self, message: dict[str, Any]) -> None:
        future = self._pending.get(message.get("id"))
        if future is None or future.done():
            return
        error = message.get("error")
        if isinstance(error, dict):
            future.set_exception(
                RpcError(
                    int(error.get("code", -32000)),
                    str(error.get("message", "Codex app-server request failed")),
                    error.get("data"),
                )
            )
        else:
            future.set_result(message.get("result"))

    async def _handle_server_request(
        self, request_id: Any, method: str, params: dict[str, Any]
    ) -> None:
        try:
            result = await self._server_request_handler(request_id, method, params)
            response = {"jsonrpc": "2.0", "id": request_id, "result": result}
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            response = {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32001, "message": str(exc)},
            }
        try:
            await self._write(response)
        except (BrokenPipeError, ConnectionResetError, RpcDisconnected):
            # The child exited while an approval/user-input request was pending.
            # disconnect() already cancelled sibling tasks and pending RPCs.
            return

    async def drain_server_requests(self, timeout: float = 0.25) -> None:
        """Give resolved callbacks a bounded chance to write their response."""
        tasks = tuple(self._server_request_tasks)
        if tasks:
            await asyncio.wait(tasks, timeout=timeout)

    def disconnect(self, reason: str) -> None:
        self.status.running = False
        self.status.initialized = False
        self.status.last_error = reason
        self._writer = None
        for task in tuple(self._server_request_tasks):
            task.cancel()
        self._server_request_tasks.clear()
        for future in self._pending.values():
            if not future.done():
                future.set_exception(RpcDisconnected(reason))
        self._pending.clear()
