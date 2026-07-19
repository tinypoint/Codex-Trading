from __future__ import annotations

import asyncio
import re
from functools import partial
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from codex_trading.server.redaction import redact_sensitive_text
from codex_trading.trading.profiles import (
    list_profiles,
    load_selected_profile_id,
    profile_by_id,
    save_selected_profile_id,
)
from codex_trading.trading.service import (
    check_connection,
    get_account,
    get_history,
    get_open_orders,
    get_positions,
    get_quote,
)

router = APIRouter(prefix="/trading", tags=["trading-readonly"])
_PROFILE_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,127}\Z")
_SYMBOL = re.compile(r"[A-Za-z0-9][A-Za-z0-9&./:_-]{0,63}\Z")
_SENSITIVE_KEY_PARTS = frozenset(
    {
        "apikey",
        "token",
        "secret",
        "accesstoken",
        "refreshtoken",
        "clientsecret",
        "privatekey",
        "passphrase",
        "authorization",
        "cookie",
        "cookies",
        "session",
        "credential",
        "credentials",
        "password",
    }
)


class SelectionRequest(BaseModel):
    profile_id: str = Field(min_length=1, max_length=128)


def _profile_id(value: str) -> str:
    if not _PROFILE_ID.fullmatch(value):
        raise HTTPException(status_code=400, detail="invalid profile_id")
    return value


def _safe(value: Any, key: str = "") -> Any:
    normalized_key = re.sub(r"[^a-z0-9]", "", key.casefold())
    if any(
        normalized_key == part or normalized_key.startswith(part) or normalized_key.endswith(part)
        for part in _SENSITIVE_KEY_PARTS
    ):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(k): _safe(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [_safe(item) for item in value]
    if isinstance(value, tuple):
        return [_safe(item) for item in value]
    if isinstance(value, str):
        return redact_sensitive_text(value)
    return value


async def _call(function: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
    try:
        result = await asyncio.to_thread(partial(function, *args, **kwargs))
    except (ImportError, ModuleNotFoundError, OSError, RuntimeError, ValueError) as exc:
        return {"status": "error", "error": redact_sensitive_text(str(exc))}
    if not isinstance(result, dict):
        return {"status": "error", "error": "connector returned an invalid response"}
    return _safe(result)


@router.get("/profiles")
async def profiles() -> dict[str, Any]:
    def load() -> dict[str, Any]:
        selected = load_selected_profile_id()
        return {
            "status": "ok",
            "selected_profile": selected,
            "profiles": [
                {
                    "id": profile.id,
                    "connector": profile.connector,
                    "label": profile.label,
                    "environment": profile.environment,
                    "transport": profile.transport,
                    "capabilities": list(profile.capabilities),
                    "readonly": True,
                    "selected": profile.id == selected,
                    "notes": profile.notes,
                }
                for profile in list_profiles()
            ],
        }

    return await asyncio.to_thread(load)


@router.post("/selection")
async def select_profile(payload: SelectionRequest) -> dict[str, Any]:
    profile_id = _profile_id(payload.profile_id)

    def select() -> dict[str, Any]:
        profile = profile_by_id(profile_id)
        save_selected_profile_id(profile.id)
        return {"status": "ok", "selected_profile": profile.id, "readonly": True}

    try:
        return await asyncio.to_thread(select)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=redact_sensitive_text(str(exc))) from exc


@router.get("/check")
async def check(profile_id: Annotated[str, Query(min_length=1, max_length=128)]) -> dict[str, Any]:
    return await _call(check_connection, _profile_id(profile_id))


@router.get("/account")
async def account(
    profile_id: Annotated[str, Query(min_length=1, max_length=128)],
) -> dict[str, Any]:
    return await _call(get_account, _profile_id(profile_id))


@router.get("/positions")
async def positions(
    profile_id: Annotated[str, Query(min_length=1, max_length=128)],
) -> dict[str, Any]:
    return await _call(get_positions, _profile_id(profile_id))


@router.get("/orders")
async def orders(
    profile_id: Annotated[str, Query(min_length=1, max_length=128)],
    include_executions: bool = False,
) -> dict[str, Any]:
    return await _call(
        get_open_orders,
        _profile_id(profile_id),
        include_executions=include_executions,
    )


@router.get("/quote")
async def quote(
    profile_id: Annotated[str, Query(min_length=1, max_length=128)],
    symbol: Annotated[str, Query(min_length=1, max_length=64)],
) -> dict[str, Any]:
    if not _SYMBOL.fullmatch(symbol):
        raise HTTPException(status_code=400, detail="invalid symbol")
    return await _call(get_quote, symbol, _profile_id(profile_id))


@router.get("/history")
async def history(
    profile_id: Annotated[str, Query(min_length=1, max_length=128)],
    symbol: Annotated[str, Query(min_length=1, max_length=64)],
    period: Annotated[str, Query(min_length=1, max_length=16)] = "1d",
    limit: Annotated[int, Query(ge=1, le=1000)] = 90,
) -> dict[str, Any]:
    if not _SYMBOL.fullmatch(symbol):
        raise HTTPException(status_code=400, detail="invalid symbol")
    return await _call(
        get_history,
        symbol,
        _profile_id(profile_id),
        period=period,
        limit=limit,
    )
