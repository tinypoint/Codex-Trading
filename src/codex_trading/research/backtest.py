from __future__ import annotations

import json
from pathlib import Path

from codex_trading.backtest.runner import run_backtest_directory


def run_backtest(run_dir: str, timeout: float = 300) -> str:
    """Run one validated strategy directory in the isolated backtest worker."""
    root = Path(run_dir).expanduser().resolve()
    try:
        if not root.is_dir():
            raise FileNotFoundError(root)
        if not (root / "config.json").is_file():
            raise FileNotFoundError(root / "config.json")
        if timeout <= 0 or timeout > 300:
            raise ValueError("timeout must be greater than 0 and at most 300 seconds")
        metrics = run_backtest_directory(root, timeout=timeout)
        artifacts = {
            path.name: str(path) for path in (root / "artifacts").glob("**/*") if path.is_file()
        }
        return _json(
            {
                "status": "ok",
                "exit_code": 0,
                "stdout": "",
                "stderr": "",
                "artifacts": dict(sorted(artifacts.items())),
                "run_dir": str(root),
                "metrics": metrics,
            }
        )
    except Exception as exc:
        return _json(
            {
                "status": "error",
                "error": str(exc),
                "error_type": type(exc).__name__,
                "run_dir": str(root),
            }
        )


def _json(payload: dict[str, object]) -> str:
    return json.dumps(payload, ensure_ascii=False, allow_nan=False, default=str)
