from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
from typing import Any

from fastapi import APIRouter, Request

from codex_trading.mcp.allowlist import EXPECTED_TOOLS
from codex_trading.server.redaction import redact_sensitive_text

router = APIRouter()


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    codex = request.app.state.codex
    return {
        "status": "ok" if codex.initialized else "degraded",
        "codex_app_server": "ready" if codex.initialized else "unavailable",
    }


@router.get("/api/system/status")
async def system_status(request: Request) -> dict[str, Any]:
    codex = request.app.state.codex
    settings = request.app.state.settings
    executable = shutil.which(settings.codex_command[0])
    version: str | None = None
    if executable:
        try:
            completed = await asyncio.to_thread(
                subprocess.run,
                [executable, "--version"],
                check=False,
                capture_output=True,
                text=True,
                timeout=2,
            )
            version = completed.stdout.strip() or None
        except (OSError, subprocess.TimeoutExpired):
            pass
    logged_in: bool | None = None
    mcp_servers: list[dict[str, Any]] = []
    if codex.initialized:
        try:
            account = await codex.rpc.request("account/read", {"refreshToken": False})
            logged_in = account.get("account") is not None or not account.get(
                "requiresOpenaiAuth", True
            )
        except Exception:
            logged_in = None
        try:
            mcp = await codex.rpc.request("mcpServerStatus/list", {"limit": 100})
            for server in mcp.get("data", []):
                tools = server.get("tools") or {}
                mcp_servers.append(
                    {
                        "name": server.get("name"),
                        "status": server.get("status") or ("ready" if tools else "connected"),
                        "tools": len(tools),
                    }
                )
        except Exception:
            pass
    return {
        "codex_installed": executable is not None,
        "codex_version": version,
        "app_server_running": codex.running,
        "app_server_initialized": codex.initialized,
        "logged_in": logged_in,
        "mcp_servers": mcp_servers,
        "last_error": redact_sensitive_text(codex.last_error) if codex.last_error else None,
        "codex_home": str(settings.codex_home),
        "repository_root": str(settings.repository_root),
        "config_file": str(settings.codex_home / "config.toml"),
        "config_present": (settings.codex_home / "config.toml").is_file(),
        "expected_mcp_tools": len(EXPECTED_TOOLS),
        "environment": {
            "tushare": bool(os.environ.get("TUSHARE_TOKEN")),
            "alpha_vantage": bool(os.environ.get("ALPHA_VANTAGE_API_KEY")),
            "finnhub": bool(os.environ.get("FINNHUB_API_KEY")),
            "longbridge": all(
                os.environ.get(name)
                for name in (
                    "LONGBRIDGE_APP_KEY",
                    "LONGBRIDGE_APP_SECRET",
                    "LONGBRIDGE_ACCESS_TOKEN",
                )
            ),
        },
    }
