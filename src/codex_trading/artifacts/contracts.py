from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
from typing import Any

REQUIRED_ARTIFACTS = frozenset({"equity", "metrics", "trades"})

# Compatibility contract migrated from Vibe-Trading src/core/runner.py at the
# frozen baseline. Do not alter columns during parity migration.
ARTIFACTS_SPEC: dict[str, Any] = {
    "defaults": {"required": ["equity", "metrics", "trades"]},
    "schemas": {
        "equity_csv": {
            "columns": [
                {"name": "timestamp", "type": "string"},
                {"name": "ret", "type": "float"},
                {"name": "equity", "type": "float"},
                {"name": "drawdown", "type": "float"},
            ]
        },
        "metrics_csv": {
            "columns": [
                {"name": "final_value", "type": "float"},
                {"name": "total_return", "type": "float"},
                {"name": "annual_return", "type": "float"},
                {"name": "max_drawdown", "type": "float"},
                {"name": "sharpe", "type": "float"},
                {"name": "win_rate", "type": "float"},
                {"name": "trade_count", "type": "integer"},
            ]
        },
        "trade_log": {
            "columns": [
                {"name": "timestamp", "type": "string"},
                {"name": "code", "type": "string"},
                {"name": "side", "type": "string"},
                {"name": "price", "type": "float"},
                {"name": "qty", "type": "float"},
                {"name": "reason", "type": "string"},
            ]
        },
    },
    "artifacts": {
        "equity": {"schema": "equity_csv", "path": "artifacts/equity.csv"},
        "metrics": {"schema": "metrics_csv", "path": "artifacts/metrics.csv"},
        "trades": {"schema": "trade_log", "path": "artifacts/trades.csv"},
        "positions": {"schema": "positions_csv", "path": "artifacts/positions.csv"},
        "run_card_json": {"schema": "json", "path": "run_card.json"},
        "run_card_md": {"schema": "markdown", "path": "run_card.md"},
    },
}


def expand_artifacts_spec(
    spec: Mapping[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    """Expand the baseline schema references into artifact metadata."""
    if not isinstance(spec, Mapping):
        return {}
    schemas = spec.get("schemas") or {}
    artifacts = spec.get("artifacts") or {}
    defaults = spec.get("defaults") or {}
    required = set(defaults.get("required") or [])
    expanded: dict[str, dict[str, Any]] = {}
    for name, meta in artifacts.items():
        if not isinstance(meta, Mapping):
            continue
        schema_name = meta.get("schema")
        schema = schemas.get(schema_name, {}) if isinstance(schemas, Mapping) else {}
        expanded[name] = {
            "path": meta.get("path"),
            "required": bool(meta.get("required", name in required)),
            "columns": deepcopy(meta.get("columns") or schema.get("columns")),
        }
    return expanded


class ArtifactLayout:
    """Canonical paths inside a backtest run directory."""

    def __init__(self, run_dir: Path) -> None:
        self.run_dir = run_dir.resolve()

    @property
    def config_path(self) -> Path:
        return self.run_dir / "config.json"

    @property
    def code_dir(self) -> Path:
        return self.run_dir / "code"

    @property
    def artifacts_dir(self) -> Path:
        return self.run_dir / "artifacts"

    @property
    def reports_dir(self) -> Path:
        return self.run_dir / "reports"

    @property
    def logs_dir(self) -> Path:
        return self.run_dir / "logs"

    def resolve(self, relative_path: str | Path) -> Path:
        target = (self.run_dir / relative_path).resolve()
        if not target.is_relative_to(self.run_dir):
            raise ValueError(f"artifact path escapes run directory: {relative_path}")
        return target

    def ensure(self) -> None:
        for directory in (
            self.run_dir,
            self.code_dir,
            self.artifacts_dir,
            self.reports_dir,
            self.logs_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
