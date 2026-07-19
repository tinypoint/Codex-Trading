from __future__ import annotations

import asyncio
from functools import partial
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request

from ..runs import (
    ArtifactTooLarge,
    InvalidRunId,
    MalformedArtifact,
    RunArtifactStore,
    RunNotFound,
    UnsafeRunPath,
)

router = APIRouter(prefix="/runs", tags=["runs"])


def _store(request: Request) -> RunArtifactStore:
    settings = request.app.state.settings
    return RunArtifactStore(settings.runs_dir or settings.repository_root / "runs")


def _raise_http(exc: Exception) -> None:
    if isinstance(exc, InvalidRunId):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if isinstance(exc, RunNotFound):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, UnsafeRunPath):
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if isinstance(exc, ArtifactTooLarge):
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    if isinstance(exc, MalformedArtifact):
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise exc


@router.get("")
async def list_runs(
    request: Request, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[dict[str, Any]]:
    try:
        return await asyncio.to_thread(_store(request).list_runs, limit)
    except Exception as exc:
        _raise_http(exc)


@router.get("/{run_id}/code")
async def get_run_code(run_id: str, request: Request) -> dict[str, str]:
    try:
        return await asyncio.to_thread(_store(request).code, run_id)
    except Exception as exc:
        _raise_http(exc)


@router.get("/{run_id}/pine")
async def get_run_pine(run_id: str, request: Request) -> dict[str, Any]:
    try:
        return await asyncio.to_thread(_store(request).pine, run_id)
    except Exception as exc:
        _raise_http(exc)


@router.get("/{run_id}")
async def get_run(
    run_id: str,
    request: Request,
    chart_payload: Annotated[str | None, Query()] = None,
    chart_symbol: Annotated[str | None, Query()] = None,
) -> dict[str, Any]:
    try:
        return await asyncio.to_thread(
            partial(
                _store(request).detail,
                run_id,
                chart_payload=chart_payload,
                chart_symbol=chart_symbol,
            )
        )
    except Exception as exc:
        _raise_http(exc)
