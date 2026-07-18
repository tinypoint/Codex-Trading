from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from codex_trading.artifacts.json_io import json_safe, write_strict_json

SCHEMA_VERSION = "0.1"
_SUMMARY_KEYS = ("codes", "start_date", "end_date", "interval", "engine", "initial_cash", "source")


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json_hash(value: Mapping[str, Any]) -> str:
    payload = json.dumps(
        {key: item for key, item in value.items() if not str(key).startswith("_")},
        sort_keys=True,
        default=str,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def write_run_card(
    run_dir: Path,
    config: Mapping[str, Any],
    metrics: Mapping[str, Any],
    *,
    data_sources: Sequence[str] | None = None,
    strategy_path: Path | None = None,
    warnings: Sequence[str] | None = None,
) -> dict[str, Any]:
    run_dir.mkdir(parents=True, exist_ok=True)
    config_path = run_dir / "config.json"
    reproducibility = {
        "config_hash": _file_hash(config_path) if config_path.is_file() else _json_hash(config)
    }
    if strategy_path is not None and strategy_path.is_file():
        reproducibility["strategy_hash"] = _file_hash(strategy_path)
    candidates = [
        path for path in (config_path, strategy_path) if path is not None and path.is_file()
    ]
    artifacts_dir = run_dir / "artifacts"
    if artifacts_dir.is_dir():
        candidates.extend(path for path in artifacts_dir.rglob("*") if path.is_file())
    artifacts = [
        {
            "path": path.relative_to(run_dir).as_posix(),
            "size_bytes": path.stat().st_size,
            "sha256": _file_hash(path),
        }
        for path in sorted(set(candidates), key=lambda item: item.relative_to(run_dir).as_posix())
    ]
    scalar_metrics = {
        key: value
        for key, value in metrics.items()
        if value is None or isinstance(value, (str, int, float, bool))
    }
    card = json_safe(
        {
            "schema_version": SCHEMA_VERSION,
            "generated_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "run_dir": str(run_dir),
            "backtest": {key: config[key] for key in _SUMMARY_KEYS if key in config},
            "reproducibility": reproducibility,
            "data_sources": list(data_sources or []),
            "metrics": scalar_metrics,
            "warnings": list(warnings or []),
            "artifacts": artifacts,
        }
    )
    write_strict_json(run_dir / "run_card.json", card)
    (run_dir / "run_card.md").write_text(_markdown(card), encoding="utf-8")
    return card


def _markdown(card: Mapping[str, Any]) -> str:
    lines = ["# Backtest Run Card", "", f"Generated: {card['generated_at']}", "", "## Metrics", ""]
    metrics = card.get("metrics", {})
    lines.extend(f"- {key}: {value}" for key, value in metrics.items())
    lines.extend(["", "## Artifacts", ""])
    lines.extend(
        f"- `{item['path']}` ({item['size_bytes']} bytes, sha256 `{item['sha256']}`)"
        for item in card.get("artifacts", [])
    )
    warnings = card.get("warnings", [])
    if warnings:
        lines.extend(["", "## Warnings", ""])
        lines.extend(f"- {warning}" for warning in warnings)
    return "\n".join(lines) + "\n"
