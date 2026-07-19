"""Release audit for the Codex-native migration boundary."""

from __future__ import annotations

import ast
import asyncio
import subprocess
from pathlib import Path
from typing import Any

from codex_trading.mcp.allowlist import EXPECTED_TOOLS, FORBIDDEN_WRITE_TERMS
from codex_trading.mcp.server import mcp

FORBIDDEN_IMPORT_ROOTS = frozenset(
    {"agent", "backtest", "langchain", "langgraph", "providers", "sessions", "src", "swarm"}
)
FORBIDDEN_RUNTIME_DIRECTORIES = frozenset({"agent", "providers", "sessions", "swarm"})
FORBIDDEN_TRADING_HTTP_TERMS = frozenset(
    {"authorize", "cancel", "halt", "mandate", "modify", "place", "runner", "submit"}
)
FORBIDDEN_FRONTEND_TERMS = frozenset(
    {
        "/channels",
        "/goal",
        "/live",
        "/mandate",
        "/settings/data-sources",
        "/settings/llm",
        "/swarm",
        "/upload",
        "LEGACY_HARNESS_UI",
        "/auth/sse-ticket",
        "apiAuth",
        "vibe_trading_api_auth_key",
    }
)
FORBIDDEN_TRACKED_RUNTIME_NAMES = frozenset(
    {
        "auth.json",
        "history.jsonl",
        "models_cache.json",
        "state.sqlite",
        "state.sqlite-shm",
        "state.sqlite-wal",
    }
)


def _check(status: bool, evidence: Any) -> dict[str, Any]:
    return {
        "status": "ok" if status else "error",
        "evidence" if status else "error": evidence,
    }


def _runtime_import_violations(package_root: Path) -> list[str]:
    violations: list[str] = []
    for path in sorted(package_root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for name in names:
                if name.split(".", 1)[0] in FORBIDDEN_IMPORT_ROOTS:
                    violations.append(f"{path.relative_to(package_root)}:{node.lineno}:{name}")
    return violations


async def _registered_tools() -> set[str]:
    return set(await mcp.get_tools())


def _trading_http_write_violations(path: Path) -> list[str]:
    """Prove the public trading adapter contains reads plus local selection only."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    violations: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
                continue
            method = decorator.func.attr.lower()
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            route = (
                decorator.args[0].value
                if decorator.args and isinstance(decorator.args[0], ast.Constant)
                else ""
            )
            target = f"{node.name} {route}".lower()
            forbidden_name = any(term in target for term in FORBIDDEN_TRADING_HTTP_TERMS)
            unexpected_mutation = method != "get" and not (
                method == "post" and route == "/selection"
            )
            if forbidden_name or unexpected_mutation:
                violations.append(f"{method.upper()} {route} -> {node.name}")
    return violations


def _frontend_legacy_violations(frontend_root: Path) -> list[str]:
    violations: list[str] = []
    for path in sorted(frontend_root.rglob("*")):
        if not path.is_file() or "__tests__" in path.parts or path.suffix not in {".ts", ".tsx"}:
            continue
        text = path.read_text(encoding="utf-8")
        for term in sorted(FORBIDDEN_FRONTEND_TERMS):
            if term in text:
                violations.append(f"{path.relative_to(frontend_root)}:{term}")
    return violations


def _tracked_runtime_violations(root: Path) -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z", ".codex", ".env", "*.pem", "*.key"],
        cwd=root,
        check=False,
        capture_output=True,
    )
    if result.returncode != 0:
        return ["unable to inspect tracked files"]
    violations: list[str] = []
    for raw in result.stdout.decode(errors="replace").split("\0"):
        if not raw or not (root / raw).exists():
            continue
        path = Path(raw)
        if (
            path.name in FORBIDDEN_TRACKED_RUNTIME_NAMES
            or path.suffix in {".pem", ".key"}
            or path.name == ".env"
        ):
            violations.append(raw)
    return violations


def run_release_audit(repository: str | Path) -> dict[str, Any]:
    """Return a deterministic, JSON-safe audit report for a repository checkout."""
    root = Path(repository).resolve()
    package_root = root / "src" / "codex_trading"
    tools = asyncio.run(_registered_tools())
    skill_files = sorted((root / ".agents" / "skills").glob("*/SKILL.md"))
    imports = _runtime_import_violations(package_root)
    forbidden_dirs = sorted(
        path.name
        for path in package_root.iterdir()
        if path.is_dir() and path.name in FORBIDDEN_RUNTIME_DIRECTORIES
    )
    write_tools = sorted(
        tool for tool in tools if any(term in tool for term in FORBIDDEN_WRITE_TERMS)
    )
    codex_config = root / ".codex" / "config.toml"
    codex_config_text = codex_config.read_text(encoding="utf-8") if codex_config.is_file() else ""
    trading_http_writes = _trading_http_write_violations(
        package_root / "server" / "api" / "trading.py"
    )
    frontend_legacy = _frontend_legacy_violations(root / "frontend" / "src")
    tracked_runtime = _tracked_runtime_violations(root)
    checks = {
        "runtime_imports": _check(
            not imports, imports if imports else "no legacy agent/provider/source imports"
        ),
        "runtime_layout": _check(
            not forbidden_dirs,
            forbidden_dirs if forbidden_dirs else "no legacy agent/provider/session/swarm package",
        ),
        "mcp_inventory": _check(
            tools == set(EXPECTED_TOOLS),
            f"{len(tools)} reviewed tools"
            if tools == set(EXPECTED_TOOLS)
            else {
                "missing": sorted(set(EXPECTED_TOOLS) - tools),
                "extra": sorted(tools - set(EXPECTED_TOOLS)),
            },
        ),
        "broker_writes": _check(
            not write_tools, write_tools if write_tools else "no write-capable MCP tool"
        ),
        "trading_http_writes": _check(
            not trading_http_writes,
            trading_http_writes
            if trading_http_writes
            else "read-only HTTP routes plus local profile selection",
        ),
        "skills": _check(
            len(skill_files) == 88,
            "88 Codex Skills"
            if len(skill_files) == 88
            else f"expected 88, found {len(skill_files)}",
        ),
        "codex_policy": _check(
            (root / "AGENTS.md").is_file() and "[mcp_servers.codex_trading]" in codex_config_text,
            "AGENTS.md and project-local Codex MCP configuration are present",
        ),
        "frontend_harness": _check(
            not frontend_legacy,
            frontend_legacy
            if frontend_legacy
            else "no legacy harness endpoints in frontend source",
        ),
        "tracked_secrets": _check(
            not tracked_runtime,
            tracked_runtime
            if tracked_runtime
            else "no tracked secrets or CODEX_HOME runtime state",
        ),
    }
    failures = {
        name: value["error"] for name, value in checks.items() if value["status"] == "error"
    }
    return {
        "status": "ok" if not failures else "error",
        "repository": str(root),
        "checks": checks,
        "failures": failures,
    }
