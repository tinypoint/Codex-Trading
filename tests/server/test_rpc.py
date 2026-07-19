from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from codex_trading.server.codex.rpc import JsonRpcClient, RpcDisconnected, RpcError


class MemoryWriter:
    def __init__(self) -> None:
        self.messages: list[dict[str, Any]] = []

    def write(self, payload: bytes) -> None:
        self.messages.append(json.loads(payload))

    async def drain(self) -> None:
        return None


@pytest.mark.asyncio
async def test_rpc_matches_out_of_order_responses_and_notifications() -> None:
    notifications: list[tuple[str, dict[str, Any]]] = []

    async def on_notification(method: str, params: dict[str, Any]) -> None:
        notifications.append((method, params))

    async def on_request(_request_id: Any, _method: str, _params: dict[str, Any]) -> dict[str, Any]:
        return {"decision": "decline"}

    writer = MemoryWriter()
    client = JsonRpcClient(on_notification, on_request, request_timeout=1)
    client.attach_writer(writer)
    first = asyncio.create_task(client.request("thread/list", {}))
    second = asyncio.create_task(client.request("thread/read", {"threadId": "t1"}))
    await asyncio.sleep(0)

    assert [message["id"] for message in writer.messages] == [1, 2]
    await client.handle_line('{"jsonrpc":"2.0","id":2,"result":{"thread":{}}}')
    await client.handle_line('{"jsonrpc":"2.0","method":"turn/started","params":{"threadId":"t1"}}')
    await client.handle_line('{"jsonrpc":"2.0","id":1,"result":{"data":[]}}')

    assert await first == {"data": []}
    assert await second == {"thread": {}}
    assert notifications == [("turn/started", {"threadId": "t1"})]


@pytest.mark.asyncio
async def test_rpc_surfaces_errors_and_disconnects_pending_requests() -> None:
    async def ignore_notification(_method: str, _params: dict[str, Any]) -> None:
        return None

    async def reject_request(
        _request_id: Any, _method: str, _params: dict[str, Any]
    ) -> dict[str, Any]:
        return {"decision": "decline"}

    writer = MemoryWriter()
    client = JsonRpcClient(ignore_notification, reject_request, request_timeout=1)
    client.attach_writer(writer)
    failed = asyncio.create_task(client.request("thread/read", {"threadId": "missing"}))
    await asyncio.sleep(0)
    await client.handle_line(
        '{"jsonrpc":"2.0","id":1,"error":{"code":-32602,"message":"not found"}}'
    )
    with pytest.raises(RpcError, match="not found"):
        await failed

    pending = asyncio.create_task(client.request("thread/list", {}))
    await asyncio.sleep(0)
    client.disconnect("child exited")
    with pytest.raises(RpcDisconnected, match="child exited"):
        await pending


@pytest.mark.asyncio
async def test_hanging_server_request_does_not_block_later_response() -> None:
    handler_started = asyncio.Event()
    handler_cancelled = asyncio.Event()

    async def ignore_notification(_method: str, _params: dict[str, Any]) -> None:
        return None

    async def hanging_request(
        _request_id: Any, _method: str, _params: dict[str, Any]
    ) -> dict[str, Any]:
        handler_started.set()
        try:
            await asyncio.Event().wait()
        finally:
            handler_cancelled.set()
        return {"decision": "decline"}

    writer = MemoryWriter()
    client = JsonRpcClient(ignore_notification, hanging_request, request_timeout=1)
    client.attach_writer(writer)
    pending = asyncio.create_task(client.request("thread/list", {}))
    await asyncio.sleep(0)

    await client.handle_line(
        '{"jsonrpc":"2.0","id":"approval-1","method":'
        '"item/commandExecution/requestApproval","params":{"threadId":"t1"}}'
    )
    await asyncio.wait_for(handler_started.wait(), timeout=1)
    await client.handle_line('{"jsonrpc":"2.0","id":1,"result":{"data":[]}}')
    assert await asyncio.wait_for(pending, timeout=1) == {"data": []}

    client.disconnect("test complete")
    await asyncio.wait_for(handler_cancelled.wait(), timeout=1)
