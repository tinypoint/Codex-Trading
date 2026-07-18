"""Release audit for the Codex-native migration boundary."""

from __future__ import annotations

import ast
import asyncio
from pathlib import Path
from typing import Any

from codex_trading.mcp.allowlist import EXPECTED_TOOLS, FORBIDDEN_WRITE_TERMS
from codex_trading.mcp.server import mcp

FORBIDDEN_IMPORT_ROOTS = frozenset(
    {"agent", "backtest", "langchain", "langgraph", "providers", "sessions", "src", "swarm"}
)
FORBIDDEN_RUNTIME_DIRECTORIES = frozenset({"agent", "providers", "sessions", "swarm"})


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
        "skills": _check(
            len(skill_files) == 88,
            "88 Codex Skills"
            if len(skill_files) == 88
            else f"expected 88, found {len(skill_files)}",
        ),
        "codex_policy": _check(
            (root / "AGENTS.md").is_file() and (root / ".codex" / "config.toml.example").is_file(),
            "AGENTS.md and Codex MCP configuration are present",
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
