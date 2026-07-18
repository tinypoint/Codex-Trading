from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from codex_trading.artifacts.json_io import write_strict_json


class MonteCarloConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    n_simulations: int = Field(default=1000, ge=1)


class ValidationConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    monte_carlo: MonteCarloConfig | None = None


class BacktestConfig(BaseModel):
    """Permissive compatibility model for baseline ``config.json`` files."""

    model_config = ConfigDict(extra="allow")

    source: str = "auto"
    codes: list[str] = Field(default_factory=list)
    start_date: str | None = None
    end_date: str | None = None
    initial_cash: float = Field(default=100_000, gt=0)
    strategy: dict[str, Any] = Field(default_factory=dict)
    validation: ValidationConfig | None = None
    artifacts_spec: dict[str, Any] | None = None

    def write(self, path: Path) -> None:
        write_strict_json(path, self.model_dump(mode="json", exclude_none=True))


def load_backtest_config(path: Path) -> BacktestConfig:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return BacktestConfig.model_validate(payload)
