from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ..codex.approvals import (
    ApprovalAlreadyDecided,
    ApprovalExpired,
    ApprovalNotFound,
)

router = APIRouter(prefix="/sessions/{thread_id}/approvals", tags=["approvals"])


class ApprovalDecisionBody(BaseModel):
    decision: Literal["accept", "decline"]


@router.get("")
async def pending_approvals(thread_id: str, request: Request) -> list[dict[str, Any]]:
    return request.app.state.codex.approvals.pending_for_thread(thread_id)


@router.post("/{approval_id}")
async def decide_approval(
    thread_id: str,
    approval_id: str,
    body: ApprovalDecisionBody,
    request: Request,
) -> dict[str, Any]:
    broker = request.app.state.codex.approvals
    try:
        return broker.decide(thread_id, approval_id, body.decision)
    except ApprovalNotFound as exc:
        raise HTTPException(status_code=404, detail="Approval not found") from exc
    except ApprovalAlreadyDecided as exc:
        raise HTTPException(status_code=409, detail="Approval already decided") from exc
    except ApprovalExpired as exc:
        raise HTTPException(status_code=410, detail="Approval expired") from exc
