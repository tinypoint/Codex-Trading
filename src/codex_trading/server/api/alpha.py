from __future__ import annotations

import asyncio
import re
import time
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from codex_trading.factors.registry import RegistryError, get_default_registry

from ..alpha import AlphaJobError, AlphaJobManager, parse_period, sse_frame

router = APIRouter(prefix="/alpha", tags=["alpha-zoo"])
_ALPHA_ID = re.compile(r"[a-z][a-z0-9]+_[a-z0-9_]{1,64}\Z")
_JOB_ID = re.compile(r"[a-f0-9]{32}\Z")
_ZOOS = {"alpha101", "gtja191", "qlib158", "academic", "fundamental"}
_UNIVERSE_ALIASES = {"csi300": "equity_cn", "sp500": "equity_us", "btc-usdt": "crypto"}
_UNIVERSES = {"equity_us", "equity_cn", "equity_hk", "equity_in", "crypto", "futures"}
_SORTS = {"ir", "ic_mean", "ic_positive_ratio", "ic_count"}
_SOURCE_MAX_CHARS = 100_000
_SOURCE_MAX_BYTES = 200_000
_SOURCE_TRUNCATED = "\n# source truncated by API safety limit\n"


class BenchRequest(BaseModel):
    zoo: str = Field(min_length=1, max_length=64)
    universe: str = Field(min_length=1, max_length=64)
    period: str = Field(min_length=4, max_length=32)
    top: int = Field(default=20, ge=1, le=100)

    @field_validator("zoo")
    @classmethod
    def valid_zoo(cls, value: str) -> str:
        if value not in _ZOOS:
            raise ValueError("unknown zoo")
        return value

    @field_validator("universe")
    @classmethod
    def valid_universe(cls, value: str) -> str:
        if value not in _UNIVERSE_ALIASES:
            raise ValueError("unknown benchmark universe")
        return value

    @field_validator("period")
    @classmethod
    def valid_period(cls, value: str) -> str:
        parse_period(value)
        return value


class CompareRequest(BaseModel):
    alpha_ids: list[str] = Field(min_length=2, max_length=20)
    universe: str = Field(min_length=1, max_length=64)
    period: str = Field(min_length=4, max_length=32)
    sort: str = Field(default="ir", min_length=1, max_length=32)

    @field_validator("alpha_ids")
    @classmethod
    def valid_ids(cls, values: list[str]) -> list[str]:
        distinct = list(dict.fromkeys(values))
        if len(distinct) < 2 or any(not _ALPHA_ID.fullmatch(value) for value in distinct):
            raise ValueError("provide 2 to 20 distinct valid alpha ids")
        return distinct

    @field_validator("universe")
    @classmethod
    def valid_universe(cls, value: str) -> str:
        if value not in _UNIVERSE_ALIASES:
            raise ValueError("unknown benchmark universe")
        return value

    @field_validator("period")
    @classmethod
    def valid_period(cls, value: str) -> str:
        parse_period(value)
        return value

    @field_validator("sort")
    @classmethod
    def valid_sort(cls, value: str) -> str:
        if value not in _SORTS:
            raise ValueError("unknown ranking metric")
        return value


def _manager(request: Request) -> AlphaJobManager:
    return request.app.state.alpha_jobs


def _bounded_source(source: Any) -> str:
    if not isinstance(source, str):
        return "# source unavailable"
    bounded = source[:_SOURCE_MAX_CHARS]
    encoded = bounded.encode("utf-8", errors="replace")
    if len(source) <= _SOURCE_MAX_CHARS and len(encoded) <= _SOURCE_MAX_BYTES:
        return bounded
    return encoded[:_SOURCE_MAX_BYTES].decode("utf-8", errors="ignore") + _SOURCE_TRUNCATED


@router.get("/list")
async def list_alphas(
    zoo: Annotated[str | None, Query(max_length=64)] = None,
    theme: Annotated[str | None, Query(max_length=64)] = None,
    universe: Annotated[str | None, Query(max_length=64)] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
) -> dict[str, Any]:
    if zoo is not None and zoo not in _ZOOS:
        raise HTTPException(status_code=400, detail="unknown zoo")
    normalized_universe = _UNIVERSE_ALIASES.get(universe or "", universe)
    if normalized_universe is not None and normalized_universe not in _UNIVERSES:
        raise HTTPException(status_code=400, detail="unknown universe")

    def load() -> dict[str, Any]:
        registry = get_default_registry()
        ids = registry.list(zoo=zoo, theme=theme, universe=normalized_universe)
        alphas = []
        for alpha_id in ids[:limit]:
            alpha = registry.get(alpha_id)
            meta = alpha.meta
            alphas.append(
                {
                    "id": alpha.id,
                    "zoo": alpha.zoo,
                    "theme": meta.get("theme", []),
                    "universe": meta.get("universe", []),
                    "nickname": meta.get("nickname"),
                    "decay_horizon": meta.get("decay_horizon"),
                    "min_warmup_bars": meta.get("min_warmup_bars"),
                    "requires_sector": bool(meta.get("requires_sector", False)),
                }
            )
        return {
            "status": "ok",
            "alphas": alphas,
            "total": len(ids),
            "returned": len(alphas),
            "truncated": len(ids) > len(alphas),
        }

    return await asyncio.to_thread(load)


@router.post("/bench", status_code=202)
async def start_bench(payload: BenchRequest, request: Request) -> dict[str, str]:
    try:
        job_id = _manager(request).start("bench", payload.model_dump())
    except AlphaJobError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    return {"status": "ok", "job_id": job_id}


@router.post("/compare", status_code=202)
async def start_compare(payload: CompareRequest, request: Request) -> dict[str, str]:
    try:
        job_id = _manager(request).start("compare", payload.model_dump())
    except AlphaJobError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    return {"status": "ok", "job_id": job_id}


async def _stream(job_id: str, request: Request, kind: str) -> StreamingResponse:
    if not _JOB_ID.fullmatch(job_id):
        raise HTTPException(status_code=400, detail="invalid job_id")
    manager = _manager(request)
    snapshot = manager.snapshot(job_id)
    if snapshot is None or snapshot["kind"] != kind:
        raise HTTPException(status_code=404, detail="alpha job not found")

    async def events():
        previous = -1
        last_ping = time.monotonic()
        while True:
            if await request.is_disconnected():
                manager.cancel(job_id, "stream disconnected")
                return
            current = manager.snapshot(job_id)
            if current is None:
                yield sse_frame("error", {"message": "alpha job expired"})
                yield sse_frame("done", {"job_id": job_id})
                return
            progress = current["progress"]
            done = int(progress.get("n_done") or 0)
            if done != previous:
                yield sse_frame("progress", progress)
                previous = done
            if current["status"] == "done":
                yield sse_frame("result", current["result"] or {})
                yield sse_frame("done", {"job_id": job_id})
                return
            if current["status"] in {"error", "cancelled"}:
                yield sse_frame("error", {"message": current["error"] or "alpha job failed"})
                yield sse_frame("done", {"job_id": job_id})
                return
            if time.monotonic() - last_ping >= 10:
                yield ": ping\n\n"
                last_ping = time.monotonic()
            await asyncio.sleep(0.1)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/bench/{job_id}/stream")
async def stream_bench(job_id: str, request: Request) -> StreamingResponse:
    return await _stream(job_id, request, "bench")


@router.get("/compare/{job_id}/stream")
async def stream_compare(job_id: str, request: Request) -> StreamingResponse:
    return await _stream(job_id, request, "compare")


@router.delete("/{kind}/{job_id}")
async def cancel_job(kind: str, job_id: str, request: Request) -> dict[str, Any]:
    if kind not in {"bench", "compare"} or not _JOB_ID.fullmatch(job_id):
        raise HTTPException(status_code=400, detail="invalid alpha job")
    snapshot = _manager(request).snapshot(job_id)
    if snapshot is None or snapshot["kind"] != kind:
        raise HTTPException(status_code=404, detail="alpha job not found")
    return {"status": "cancelled" if _manager(request).cancel(job_id) else snapshot["status"]}


@router.get("/{alpha_id}")
async def get_alpha(alpha_id: str) -> dict[str, Any]:
    if not _ALPHA_ID.fullmatch(alpha_id):
        raise HTTPException(status_code=400, detail="invalid alpha_id")

    def load() -> dict[str, Any]:
        registry = get_default_registry()
        alpha = registry.get(alpha_id)
        try:
            source = _bounded_source(registry.get_source(alpha_id))
        except (OSError, RegistryError, RuntimeError, TypeError, UnicodeError, ValueError):
            source = "# source unavailable"
        return {
            "status": "ok",
            "alpha": {
                "id": alpha.id,
                "zoo": alpha.zoo,
                "module_path": alpha.module_path,
                "meta": alpha.meta,
            },
            "source_code": source,
        }

    try:
        return await asyncio.to_thread(load)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="alpha_id not found") from exc
