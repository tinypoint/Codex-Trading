from __future__ import annotations

import math
import time
from collections.abc import Callable, Iterable
from typing import Any

import pandas as pd

from codex_trading.factors.analysis import compute_ic_series
from codex_trading.factors.registry import Registry, RegistryError, SkipAlpha

ProgressCallback = Callable[[int, int, str], None]


def forward_returns(panel: dict[str, pd.DataFrame], horizon: int = 1) -> pd.DataFrame:
    if horizon < 1:
        raise ValueError("horizon must be >= 1")
    if "close" not in panel:
        raise ValueError("panel requires close prices")
    return panel["close"].shift(-horizon) / panel["close"] - 1


def run_bench(
    zoo: str,
    panel: dict[str, pd.DataFrame],
    *,
    horizon: int = 1,
    top: int = 20,
    registry: Registry | None = None,
    only: Iterable[str] | None = None,
    on_progress: ProgressCallback | None = None,
) -> dict[str, Any]:
    """Compute IC/IR for a zoo against an explicit point-in-time panel."""
    started = time.monotonic()
    active_registry = registry or Registry()
    alpha_ids = active_registry.list(zoo=zoo)
    if only is not None:
        requested = set(only)
        alpha_ids = [alpha_id for alpha_id in alpha_ids if alpha_id in requested]
    if not alpha_ids:
        return {"status": "error", "zoo": zoo, "error": "no matching alphas"}
    returns = forward_returns(panel, horizon)
    rows: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    for index, alpha_id in enumerate(alpha_ids, start=1):
        try:
            factor = active_registry.compute(alpha_id, panel)
            ic = compute_ic_series(factor, returns)
            if ic.empty:
                raise ValueError("empty IC series")
            mean = float(ic.mean())
            standard_deviation = float(ic.std())
            metadata = active_registry.get(alpha_id).meta
            row = {
                "id": alpha_id,
                "ic_mean": round(mean, 6),
                "ic_std": round(standard_deviation, 6),
                "ir": round(mean / standard_deviation if standard_deviation > 0 else 0, 4),
                "ic_positive_ratio": round(float((ic > 0).mean()), 4),
                "ic_count": len(ic),
                "theme": metadata.get("theme", []),
                "formula_latex": metadata.get("formula_latex", ""),
            }
            row["_category"] = categorise(row)
            rows.append(row)
        except (SkipAlpha, RegistryError, KeyError, RuntimeError, ValueError) as exc:
            skipped.append({"id": alpha_id, "reason": str(exc)})
        if on_progress is not None:
            on_progress(index, len(alpha_ids), alpha_id)
    counts = {
        category: sum(row["_category"] == category for row in rows)
        for category in ("alive", "reversed", "dead")
    }
    ranked = sorted(rows, key=lambda row: row["ir"], reverse=True)
    return {
        "status": "ok",
        "zoo": zoo,
        "horizon": horizon,
        "n_alphas_tested": len(rows),
        "n_skipped": len(skipped),
        **counts,
        "by_theme": theme_breakdown(rows),
        "top5_by_ir": [_slim(row) for row in ranked[: min(5, top)]],
        "rows": rows,
        "skipped": skipped,
        "wall_seconds": round(time.monotonic() - started, 3),
    }


def t_stat(ic_mean: float, ic_std: float, count: int) -> float:
    return ic_mean / (ic_std / math.sqrt(count)) if count > 0 and ic_std > 0 else 0.0


def categorise(row: dict[str, Any]) -> str:
    statistic = t_stat(row["ic_mean"], row["ic_std"], row["ic_count"])
    if row["ic_mean"] > 0.02 and row["ic_positive_ratio"] >= 0.55 and abs(statistic) > 2:
        return "alive"
    if row["ic_mean"] < -0.02 and abs(statistic) > 2:
        return "reversed"
    return "dead"


def theme_breakdown(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = {}
    for row in rows:
        for theme in row.get("theme") or ["uncategorised"]:
            bucket = result.setdefault(theme, {"alive": 0, "reversed": 0, "dead": 0, "count": 0})
            bucket[row["_category"]] += 1
            bucket["count"] += 1
    return result


def _slim(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "ic_mean": row["ic_mean"],
        "ir": row["ir"],
        "theme": row["theme"],
        "formula_latex": row["formula_latex"],
        "category": row["_category"],
    }
