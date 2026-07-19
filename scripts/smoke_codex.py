#!/usr/bin/env python3
"""Smoke the real Codex app-server using only this repository's CODEX_HOME."""

from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import subprocess
from pathlib import Path

from codex_trading.server.codex.client import CodexClient
from codex_trading.server.codex.process import CodexAppServer


async def smoke(root: Path) -> None:
    app = CodexAppServer(
        command=("codex", "app-server", "--stdio", "--strict-config"),
        repository_root=root,
        codex_home=root / ".codex",
        request_timeout=20,
    )
    try:
        await app.start()
        if not app.initialized:
            raise RuntimeError(app.last_error or "Codex app-server did not initialize")
        account = await app.rpc.request("account/read", {"refreshToken": False})
        servers = await app.rpc.request("mcpServerStatus/list", {})
        print(f"real app-server initialized; account={bool(account)}; mcp_status={bool(servers)}")
        client = CodexClient(app)
        session = await client.start_thread("Codex-Trading smoke")
        thread_id = session["session_id"]
        queue, _ = app.events.subscribe(thread_id)
        try:
            await client.start_turn(
                thread_id,
                "Reply with exactly READY. Do not use network access or call any tool.",
            )
            while True:
                event = await asyncio.wait_for(queue.get(), timeout=45)
                if event.type == "tool_call":
                    tool = event.payload.get("tool")
                    raise RuntimeError(f"smoke turn unexpectedly called {tool}")
                if event.type == "attempt.failed":
                    raise RuntimeError(str(event.payload.get("error") or "smoke turn failed"))
                if event.type == "attempt.completed":
                    print("authenticated no-network/no-tool turn: ok")
                    break
        finally:
            app.events.unsubscribe(thread_id, queue)
            await client.archive_thread(thread_id)
    finally:
        await app.stop()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    expected = root / ".codex"
    if Path(os.environ.get("CODEX_HOME", expected)).resolve() != expected.resolve():
        parser.error(f"CODEX_HOME must be {expected}")
    if shutil.which("codex") is None:
        print("SKIP: codex executable is not installed")
        return 0
    env = os.environ.copy()
    env["CODEX_HOME"] = str(expected)
    status = subprocess.run(
        ["codex", "login", "status"], env=env, check=False, capture_output=True, text=True
    )
    if status.returncode != 0:
        print(f"SKIP: authenticate first with CODEX_HOME={expected} codex login")
        return 0
    asyncio.run(smoke(root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
