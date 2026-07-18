#!/usr/bin/env python3
"""Run the independent-repository and legacy-harness release audit."""

from __future__ import annotations

import json
from pathlib import Path

from codex_trading.audit import run_release_audit


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    report = run_release_audit(root)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
