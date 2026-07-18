from __future__ import annotations

import os
from pathlib import Path


def get_runtime_root() -> Path:
    """Return the private Codex-Trading runtime directory."""
    return Path(os.getenv("CODEX_TRADING_HOME", Path.home() / ".codex-trading")).expanduser()
