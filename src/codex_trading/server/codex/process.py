from __future__ import annotations

import asyncio
import os
from collections import deque
from pathlib import Path
from typing import Any

from ..redaction import redact_sensitive_text
from .approvals import ApprovalBroker
from .events import CodexEventAdapter, EventHub
from .rpc import JsonRpcClient, RpcDisconnected


class CodexAppServer:
    """Own one long-running Codex app-server child process."""

    def __init__(
        self,
        *,
        command: tuple[str, ...],
        repository_root: Path,
        codex_home: Path,
        request_timeout: float = 30.0,
        approval_timeout: float = 300.0,
        event_buffer_size: int = 1_000,
        runs_root: Path | None = None,
    ) -> None:
        self.command = command
        self.repository_root = repository_root
        self.codex_home = codex_home
        self.events = EventHub(event_buffer_size)
        self.adapter = CodexEventAdapter(self.events, runs_root or repository_root / "runs")
        self.approvals = ApprovalBroker(
            self.events, repository_root, timeout_seconds=approval_timeout
        )
        self.rpc = JsonRpcClient(
            self._handle_notification,
            self._handle_server_request,
            request_timeout=request_timeout,
        )
        self.process: asyncio.subprocess.Process | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None
        self._stderr: deque[str] = deque(maxlen=40)
        self.active_turns: dict[str, str] = {}
        self.loaded_threads: set[str] = set()
        self._lifecycle_lock = asyncio.Lock()

    @property
    def running(self) -> bool:
        return (
            self.process is not None and self.process.returncode is None and self.rpc.status.running
        )

    @property
    def initialized(self) -> bool:
        return self.rpc.status.initialized

    @property
    def last_error(self) -> str | None:
        return self.rpc.status.last_error

    async def start(self) -> None:
        async with self._lifecycle_lock:
            await self._start_locked()

    async def ensure_started(self) -> None:
        """Recover a dead child with finite backoff; never replay an interrupted turn."""
        if self.initialized:
            return
        for delay in (0.0, 0.1, 0.3):
            if delay:
                await asyncio.sleep(delay)
            await self.start()
            if self.initialized:
                return
        raise RpcDisconnected(self.last_error or "Codex app-server failed to start")

    async def _start_locked(self) -> None:
        if self.initialized:
            return
        if self.process is not None and self.process.returncode is None:
            return
        self.codex_home.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["CODEX_HOME"] = str(self.codex_home)
        self._stderr.clear()
        try:
            self.process = await asyncio.create_subprocess_exec(
                *self.command,
                cwd=self.repository_root,
                env=env,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except (FileNotFoundError, OSError) as exc:
            self.rpc.status.last_error = str(exc)
            return
        process = self.process
        assert self.process.stdin is not None
        assert self.process.stdout is not None
        self.rpc.attach_writer(self.process.stdin)
        self._reader_task = asyncio.create_task(
            self._read_stdout(process), name="codex-app-server-stdout"
        )
        self._stderr_task = asyncio.create_task(
            self._read_stderr(process), name="codex-app-server-stderr"
        )
        try:
            await self.rpc.request(
                "initialize",
                {
                    "clientInfo": {
                        "name": "codex-trading-server",
                        "title": "Codex-Trading Web",
                        "version": "0.1.0",
                    },
                    "capabilities": {"experimentalApi": False},
                },
            )
            await self.rpc.notify("initialized", {})
            self.rpc.status.initialized = True
            self.rpc.status.last_error = None
        except Exception as exc:
            initialize_error = str(exc)
            await self._stop_locked("Codex app-server initialization failed")
            self.rpc.status.last_error = initialize_error

    async def stop(self) -> None:
        async with self._lifecycle_lock:
            await self._stop_locked("Codex app-server stopped")

    async def _stop_locked(self, reason: str) -> None:
        process = self.process
        self.process = None
        self.approvals.fail_all(reason)
        await self.rpc.drain_server_requests()
        self.rpc.disconnect(reason)
        self.active_turns.clear()
        self.loaded_threads.clear()
        if process is not None and process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), timeout=5)
            except TimeoutError:
                process.kill()
                await process.wait()
        current = asyncio.current_task()
        cancelled: list[asyncio.Task[None]] = []
        for task in (self._reader_task, self._stderr_task):
            if task is not None and task is not current and not task.done():
                task.cancel()
                cancelled.append(task)
        if cancelled:
            await asyncio.gather(*cancelled, return_exceptions=True)
        self._reader_task = None
        self._stderr_task = None

    async def _read_stdout(self, process: asyncio.subprocess.Process) -> None:
        assert process.stdout is not None
        read_error: str | None = None
        try:
            while line := await process.stdout.readline():
                await self.rpc.handle_line(line)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            read_error = str(exc)
        finally:
            if read_error is not None and process.returncode is None:
                process.terminate()
            try:
                code = await asyncio.wait_for(process.wait(), timeout=5)
            except TimeoutError:
                process.kill()
                code = await process.wait()
            message = read_error or f"Codex app-server exited with status {code}"
            if self._stderr:
                message += f": {self._stderr[-1]}"
            if self.process is process:
                # Wake initialize/ordinary request futures before waiting for
                # the lifecycle lock currently held by start(), if any.
                affected_threads = tuple(self.active_turns)
                self.approvals.fail_all(message)
                self.rpc.disconnect(message)
                self.active_turns.clear()
                self.loaded_threads.clear()
                for thread_id in affected_threads:
                    self.events.publish(
                        thread_id,
                        "attempt.failed",
                        {"error": message, "reason": "app_server_exited"},
                    )
            await self._handle_unexpected_exit(process, message)

    async def _read_stderr(self, process: asyncio.subprocess.Process) -> None:
        assert process.stderr is not None
        try:
            while line := await process.stderr.readline():
                text = line.decode(errors="replace").strip()
                if text:
                    self._stderr.append(self._sanitize_stderr(text)[:1_000])
        except asyncio.CancelledError:
            raise

    async def _handle_unexpected_exit(
        self,
        process: asyncio.subprocess.Process,
        message: str,
    ) -> None:
        async with self._lifecycle_lock:
            if self.process is not process:
                return
            self.process = None
            self.rpc.disconnect(message)
            current = asyncio.current_task()
            if (
                self._stderr_task is not None
                and self._stderr_task is not current
                and not self._stderr_task.done()
            ):
                self._stderr_task.cancel()
            self._reader_task = None
            self._stderr_task = None

    async def _handle_server_request(
        self, request_id: Any, method: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        return await self.approvals.request(request_id, method, params)

    async def _handle_notification(self, method: str, params: dict[str, Any]) -> None:
        await self.adapter.handle(method, params)
        thread_id = params.get("threadId")
        if method == "turn/started" and isinstance(thread_id, str):
            turn = params.get("turn") or {}
            turn_id = turn.get("id")
            if isinstance(turn_id, str):
                self.active_turns[thread_id] = turn_id
        elif method == "turn/completed" and isinstance(thread_id, str):
            self.active_turns.pop(thread_id, None)

    def _sanitize_stderr(self, text: str) -> str:
        sanitized = text.replace(str(self.codex_home), "$CODEX_HOME")
        sanitized = sanitized.replace(str(self.repository_root), "$REPOSITORY_ROOT")
        return redact_sensitive_text(sanitized)
