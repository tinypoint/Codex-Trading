from __future__ import annotations

import asyncio
import secrets
from collections import OrderedDict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from ..redaction import redact_sensitive_text
from .events import EventHub

ApprovalDecision = Literal["accept", "decline"]


class ApprovalNotFound(KeyError):
    pass


class ApprovalAlreadyDecided(RuntimeError):
    pass


class ApprovalExpired(RuntimeError):
    pass


class UnsupportedApproval(RuntimeError):
    pass


@dataclass(slots=True)
class PendingApproval:
    approval_id: str
    rpc_request_id: Any
    method: str
    thread_id: str
    turn_id: str | None
    kind: str
    details: dict[str, Any]
    created_at: datetime
    expires_at: datetime
    future: asyncio.Future[dict[str, Any]]

    def public(self) -> dict[str, Any]:
        return {
            "approval_id": self.approval_id,
            "thread_id": self.thread_id,
            "turn_id": self.turn_id,
            "kind": self.kind,
            "details": self.details,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
        }


class ApprovalBroker:
    """Route supported app-server approvals to one browser decision, fail-closed."""

    _SUPPORTED = {
        "item/commandExecution/requestApproval",
        "item/fileChange/requestApproval",
        "execCommandApproval",
        "applyPatchApproval",
    }

    def __init__(
        self,
        events: EventHub,
        repository_root: Path,
        *,
        timeout_seconds: float = 300.0,
        terminal_capacity: int = 1_000,
    ) -> None:
        self.events = events
        self.repository_root = repository_root.resolve()
        self.timeout_seconds = timeout_seconds
        self.terminal_capacity = terminal_capacity
        self._pending: dict[str, PendingApproval] = {}
        self._terminal: OrderedDict[str, tuple[str, str]] = OrderedDict()

    async def request(
        self, rpc_request_id: Any, method: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        if method == "mcpServer/elicitation/request":
            return {"action": "decline", "content": None}
        if method not in self._SUPPORTED:
            raise UnsupportedApproval(f"Unsupported app-server request: {method}")
        thread_id = self._thread_id(method, params)
        if not thread_id:
            raise UnsupportedApproval(f"Approval request has no thread id: {method}")
        now = datetime.now(UTC)
        approval_id = secrets.token_urlsafe(24)
        pending = PendingApproval(
            approval_id=approval_id,
            rpc_request_id=rpc_request_id,
            method=method,
            thread_id=thread_id,
            turn_id=self._optional_string(params.get("turnId")),
            kind=self._kind(method),
            details=self._sanitize_details(method, params),
            created_at=now,
            expires_at=now + timedelta(seconds=self.timeout_seconds),
            future=asyncio.get_running_loop().create_future(),
        )
        self._pending[approval_id] = pending
        self.events.publish(thread_id, "approval.requested", pending.public())
        try:
            return await asyncio.wait_for(
                asyncio.shield(pending.future), timeout=self.timeout_seconds
            )
        except TimeoutError:
            if self._pending.pop(approval_id, None) is pending:
                self._remember(approval_id, thread_id, "expired")
                self.events.publish(
                    thread_id,
                    "approval.resolved",
                    {"approval_id": approval_id, "status": "expired"},
                )
            return self._response(method, "decline")
        except asyncio.CancelledError:
            if self._pending.pop(approval_id, None) is pending:
                self._remember(approval_id, thread_id, "expired")
            raise
        finally:
            self._pending.pop(approval_id, None)

    def pending_for_thread(self, thread_id: str) -> list[dict[str, Any]]:
        return [
            pending.public() for pending in self._pending.values() if pending.thread_id == thread_id
        ]

    def decide(
        self, thread_id: str, approval_id: str, decision: ApprovalDecision
    ) -> dict[str, Any]:
        pending = self._pending.get(approval_id)
        if pending is None or pending.thread_id != thread_id:
            terminal = self._terminal.get(approval_id)
            if terminal is None or terminal[0] != thread_id:
                raise ApprovalNotFound(approval_id)
            if terminal[1] == "expired":
                raise ApprovalExpired(approval_id)
            raise ApprovalAlreadyDecided(approval_id)
        self._pending.pop(approval_id)
        self._remember(approval_id, thread_id, "decided")
        response = self._response(pending.method, decision)
        if not pending.future.done():
            pending.future.set_result(response)
        self.events.publish(
            thread_id,
            "approval.resolved",
            {"approval_id": approval_id, "status": decision},
        )
        return {"approval_id": approval_id, "status": decision}

    def fail_all(self, reason: str) -> None:
        for approval_id, pending in tuple(self._pending.items()):
            self._pending.pop(approval_id, None)
            self._remember(approval_id, pending.thread_id, "expired")
            if not pending.future.done():
                pending.future.set_result(self._response(pending.method, "decline"))
            self.events.publish(
                pending.thread_id,
                "approval.resolved",
                {"approval_id": approval_id, "status": "expired", "reason": reason},
            )

    def _remember(self, approval_id: str, thread_id: str, status: str) -> None:
        self._terminal[approval_id] = (thread_id, status)
        self._terminal.move_to_end(approval_id)
        while len(self._terminal) > self.terminal_capacity:
            self._terminal.popitem(last=False)

    @staticmethod
    def _thread_id(method: str, params: dict[str, Any]) -> str:
        legacy = method in {"execCommandApproval", "applyPatchApproval"}
        key = "conversationId" if legacy else "threadId"
        value = params.get(key)
        return str(value) if isinstance(value, str) else ""

    @staticmethod
    def _optional_string(value: Any) -> str | None:
        return value if isinstance(value, str) and value else None

    @staticmethod
    def _kind(method: str) -> str:
        is_command = "command" in method.lower() or method == "execCommandApproval"
        return "command" if is_command else "file_change"

    def _sanitize_details(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        details: dict[str, Any] = {}
        reason = params.get("reason")
        if isinstance(reason, str) and reason:
            details["reason"] = redact_sensitive_text(reason[:1_000])
        command = params.get("command")
        if isinstance(command, str):
            details["command"] = redact_sensitive_text(command[:4_000])
        elif isinstance(command, list):
            joined = " ".join(str(part) for part in command)[:4_000]
            details["command"] = redact_sensitive_text(joined)
        cwd = params.get("cwd")
        if isinstance(cwd, str) and cwd:
            details["cwd"] = self._safe_path(cwd)
        file_changes = params.get("fileChanges")
        if isinstance(file_changes, dict):
            details["files"] = [self._safe_path(str(path)) for path in list(file_changes)[:50]]
        grant_root = params.get("grantRoot")
        if isinstance(grant_root, str) and grant_root:
            details["files"] = [self._safe_path(grant_root)]
        if method.startswith("item/"):
            details["item_id"] = str(params.get("itemId", ""))[:200]
        return details

    def _safe_path(self, value: str) -> str:
        path = Path(value)
        try:
            return str(path.resolve().relative_to(self.repository_root))
        except (OSError, ValueError):
            return path.name or "external-path"

    @staticmethod
    def _response(method: str, decision: ApprovalDecision) -> dict[str, Any]:
        if method in {"execCommandApproval", "applyPatchApproval"}:
            return {"decision": "approved" if decision == "accept" else "denied"}
        return {"decision": decision}
