from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any


def json_safe(value: Any) -> Any:
    """Convert non-finite numbers recursively to strict JSON null values."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, Mapping):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [json_safe(item) for item in value]
    return value


def write_strict_json(path: Path, value: Any) -> Any:
    """Write RFC-8259-compatible JSON and return the sanitized payload."""
    safe = json_safe(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(safe, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return safe

