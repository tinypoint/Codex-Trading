from __future__ import annotations

import json
import sys
from pathlib import Path

from codex_trading.backtest.runner import _RESULT_PREFIX, _execute_backtest_directory


def main() -> int:
    try:
        metrics = _execute_backtest_directory(Path(sys.argv[1]))
        payload = {"status": "ok", "metrics": metrics}
    except Exception as exc:  # noqa: BLE001 - typed envelope crosses process boundary
        payload = {"status": "error", "type": type(exc).__name__, "error": str(exc)}
    print(_RESULT_PREFIX + json.dumps(payload, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
