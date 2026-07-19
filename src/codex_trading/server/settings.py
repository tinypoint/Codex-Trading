from __future__ import annotations

import os
import shlex
from dataclasses import dataclass
from pathlib import Path


def _repository_root() -> Path:
    configured = os.environ.get("CODEX_TRADING_ROOT")
    if configured:
        return Path(configured).expanduser().resolve()
    source_root = Path(__file__).resolve().parents[3]
    if (source_root / "pyproject.toml").is_file():
        return source_root
    return Path.cwd().resolve()


def _frontend_dist(root: Path) -> Path:
    configured = os.environ.get("CODEX_TRADING_FRONTEND_DIST")
    if configured:
        return Path(configured).expanduser().resolve()
    checkout_dist = root / "frontend" / "dist"
    if checkout_dist.is_dir():
        return checkout_dist
    return Path(__file__).resolve().parents[1] / "webui"


@dataclass(frozen=True, slots=True)
class ServerSettings:
    repository_root: Path
    codex_home: Path
    frontend_dist: Path
    runs_dir: Path | None = None
    codex_command: tuple[str, ...] = ("codex", "app-server", "--stdio", "--strict-config")
    rpc_timeout_seconds: float = 30.0
    approval_timeout_seconds: float = 300.0
    event_buffer_size: int = 1_000

    @classmethod
    def from_environment(cls) -> ServerSettings:
        root = _repository_root()
        command = tuple(
            shlex.split(
                os.environ.get(
                    "CODEX_TRADING_CODEX_COMMAND",
                    "codex app-server --stdio --strict-config",
                )
            )
        )
        if not command:
            raise ValueError("CODEX_TRADING_CODEX_COMMAND cannot be empty")
        return cls(
            repository_root=root,
            codex_home=root / ".codex",
            frontend_dist=_frontend_dist(root),
            runs_dir=Path(os.environ.get("CODEX_TRADING_RUNS_DIR", root / "runs"))
            .expanduser()
            .resolve(),
            codex_command=command,
        )
