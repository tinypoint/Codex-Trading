from __future__ import annotations

from pathlib import Path

from codex_trading.contracts.config import BacktestConfig, load_backtest_config


def test_minimal_baseline_config_round_trip(tmp_path: Path) -> None:
    payload = {
        "source": "local",
        "codes": ["AAPL.US"],
        "start_date": "2023-01-01",
        "end_date": "2023-12-31",
        "initial_cash": 100000,
        "strategy": {"lookback": 20},
    }
    config = BacktestConfig.model_validate(payload)
    path = tmp_path / "config.json"
    config.write(path)

    loaded = load_backtest_config(path)
    assert loaded.source == "local"
    assert loaded.codes == ["AAPL.US"]
    assert loaded.initial_cash == 100000
    assert loaded.strategy == {"lookback": 20}


def test_unknown_baseline_fields_are_preserved() -> None:
    config = BacktestConfig.model_validate(
        {
            "source": "local",
            "codes": ["BTC-USDT"],
            "start_date": "2024-01-01",
            "end_date": "2024-02-01",
            "engine_specific_option": {"mode": "legacy"},
        }
    )
    assert config.model_dump()["engine_specific_option"] == {"mode": "legacy"}
