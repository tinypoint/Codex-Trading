from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..codex.rpc import RpcDisconnected, RpcError

router = APIRouter(prefix="/sessions", tags=["sessions"])


class CreateSession(BaseModel):
    title: str = Field(default="", max_length=200)


class RenameSession(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class SendMessage(BaseModel):
    content: str = Field(min_length=1, max_length=200_000)


async def _client(request: Request) -> Any:
    codex = request.app.state.codex
    if not codex.initialized:
        try:
            await codex.ensure_started()
        except Exception as exc:
            raise _rpc_http_error(exc) from exc
    return request.app.state.codex_client


def _rpc_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, RpcDisconnected):
        return HTTPException(status_code=503, detail=str(exc))
    if isinstance(exc, RpcError):
        status = 404 if exc.code in {-32602, -32004} else 502
        return HTTPException(status_code=status, detail=str(exc))
    return HTTPException(status_code=502, detail=str(exc))


@router.get("")
async def list_sessions(request: Request) -> list[dict[str, Any]]:
    try:
        client = await _client(request)
        return await client.list_threads()
    except HTTPException:
        raise
    except Exception as exc:
        raise _rpc_http_error(exc) from exc


@router.post("", status_code=201)
async def create_session(body: CreateSession, request: Request) -> dict[str, Any]:
    try:
        client = await _client(request)
        return await client.start_thread(body.title.strip())
    except HTTPException:
        raise
    except Exception as exc:
        raise _rpc_http_error(exc) from exc


@router.patch("/{thread_id}")
async def rename_session(thread_id: str, body: RenameSession, request: Request) -> dict[str, str]:
    try:
        client = await _client(request)
        await client.set_thread_name(thread_id, body.title.strip())
        return {"status": "ok"}
    except HTTPException:
        raise
    except Exception as exc:
        raise _rpc_http_error(exc) from exc


@router.delete("/{thread_id}")
async def delete_session(thread_id: str, request: Request) -> dict[str, str]:
    try:
        client = await _client(request)
        await client.archive_thread(thread_id)
        return {"status": "archived"}
    except HTTPException:
        raise
    except Exception as exc:
        raise _rpc_http_error(exc) from exc


@router.get("/{thread_id}/messages")
async def session_messages(thread_id: str, request: Request) -> list[dict[str, Any]]:
    try:
        client = await _client(request)
        return await client.read_messages(thread_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise _rpc_http_error(exc) from exc


@router.post("/{thread_id}/messages", status_code=202)
async def send_message(thread_id: str, body: SendMessage, request: Request) -> dict[str, str]:
    try:
        client = await _client(request)
        message_id, turn_id = await client.start_turn(thread_id, body.content)
        return {"message_id": message_id, "attempt_id": turn_id}
    except HTTPException:
        raise
    except Exception as exc:
        raise _rpc_http_error(exc) from exc


@router.post("/{thread_id}/cancel")
async def cancel_session(thread_id: str, request: Request) -> dict[str, str]:
    try:
        client = await _client(request)
        interrupted = await client.interrupt_turn(thread_id)
        return {"status": "interrupt_requested" if interrupted else "idle"}
    except HTTPException:
        raise
    except Exception as exc:
        raise _rpc_http_error(exc) from exc


@router.post("/{thread_id}/steer", status_code=202)
async def steer_session(thread_id: str, body: SendMessage, request: Request) -> dict[str, str]:
    try:
        client = await _client(request)
        message_id, turn_id = await client.steer_turn(thread_id, body.content)
        return {"message_id": message_id, "attempt_id": turn_id}
    except HTTPException:
        raise
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise _rpc_http_error(exc) from exc


@router.get("/{thread_id}/events")
async def session_events(
    thread_id: str,
    request: Request,
    last_event_id_header: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    last_event_id_query: Annotated[str | None, Query(alias="Last-Event-ID")] = None,
    replay: Annotated[str | None, Query()] = None,
) -> StreamingResponse:
    hub = request.app.state.codex.events
    raw_after = last_event_id_header or last_event_id_query
    try:
        after_id = int(raw_after) if raw_after else None
    except ValueError:
        after_id = None
    queue, replay_events = hub.subscribe(thread_id, after_id, active_only=replay == "active")

    async def stream() -> AsyncIterator[str]:
        try:
            for event in replay_events:
                yield event.encode_sse()
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                    yield event.encode_sse()
                except TimeoutError:
                    yield ": heartbeat\n\n"
        finally:
            hub.unsubscribe(thread_id, queue)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
