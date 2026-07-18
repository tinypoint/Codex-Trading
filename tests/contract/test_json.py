from __future__ import annotations

import json
import math
from pathlib import Path

from codex_trading.artifacts.json_io import write_strict_json


def test_non_finite_values_are_written_as_strict_json_null(tmp_path: Path) -> None:
    target = tmp_path / "artifacts" / "validation.json"
    safe = write_strict_json(
        target,
        {"nan": math.nan, "positive": math.inf, "nested": [1.0, -math.inf]},
    )

    assert safe == {"nan": None, "positive": None, "nested": [1.0, None]}
    assert json.loads(target.read_text(encoding="utf-8")) == safe
    assert target.read_text(encoding="utf-8").endswith("\n")
