from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from codex_trading.factors.analysis import compute_group_equity, compute_ic_series


def run_factor_analysis(
    factor_csv: str,
    return_csv: str,
    output_dir: str,
    n_groups: int = 5,
) -> str:
    """Analyze cross-sectional factor IC/IR and layered portfolio returns."""
    try:
        if not 2 <= n_groups <= 20:
            raise ValueError("n_groups must be between 2 and 20")
        factor_path = Path(factor_csv).expanduser().resolve()
        return_path = Path(return_csv).expanduser().resolve()
        if not factor_path.is_file():
            raise FileNotFoundError(factor_path)
        if not return_path.is_file():
            raise FileNotFoundError(return_path)
        target = Path(output_dir).expanduser().resolve()
        target.mkdir(parents=True, exist_ok=True)

        factor_df = pd.read_csv(factor_path, index_col=0, parse_dates=True)
        return_df = pd.read_csv(return_path, index_col=0, parse_dates=True)
        ic = compute_ic_series(factor_df, return_df)
        equity = compute_group_equity(factor_df, return_df, n_groups)
        if ic.empty:
            raise ValueError("no dates have at least five aligned factor/return observations")
        if equity.empty:
            raise ValueError("no dates have enough aligned instruments for grouping")

        ic_path = target / "ic_series.csv"
        summary_path = target / "ic_summary.json"
        equity_path = target / "group_equity.csv"
        ic.to_csv(ic_path, header=["IC"])
        equity.to_csv(equity_path)

        ic_std = float(ic.std(ddof=1))
        summary = {
            "ic_mean": round(float(ic.mean()), 6),
            "ic_std": round(ic_std, 6),
            "ir": round(float(ic.mean() / ic_std), 4) if ic_std > 0 else 0.0,
            "ic_positive_ratio": round(float((ic > 0).mean()), 4),
            "ic_count": int(ic.count()),
        }
        summary_path.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )
        return _json(
            {
                "status": "ok",
                **summary,
                "n_groups": n_groups,
                "long_short_spread": round(float(equity.iloc[-1, -1] - equity.iloc[-1, 0]), 4),
                "group_final_equity": {
                    name: round(float(value), 4) for name, value in equity.iloc[-1].items()
                },
                "output_dir": str(target),
                "files": [ic_path.name, summary_path.name, equity_path.name],
            }
        )
    except (OSError, TypeError, ValueError) as exc:
        return _json({"status": "error", "error": str(exc)})


def _json(payload: dict[str, object]) -> str:
    return json.dumps(payload, ensure_ascii=False, allow_nan=False, default=str)
