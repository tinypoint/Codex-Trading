from __future__ import annotations

import asyncio
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query

from ..correlation import CorrelationError, CorrelationProviderError, compute_correlation

router = APIRouter(tags=["research"])


@router.get("/correlation")
async def correlation(
    codes: Annotated[str, Query(min_length=3, max_length=1024)],
    days: Annotated[int, Query(ge=7, le=365)] = 90,
    method: Annotated[str, Query(min_length=4, max_length=16)] = "pearson",
) -> dict[str, Any]:
    code_list = [code.strip() for code in codes.split(",") if code.strip()]
    if any(len(code) > 64 for code in code_list):
        raise HTTPException(status_code=400, detail="asset codes must be at most 64 characters")
    try:
        return await asyncio.to_thread(compute_correlation, code_list, days, method)
    except CorrelationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except CorrelationProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
