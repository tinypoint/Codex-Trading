import pandas as pd

from codex_trading.backtest.validation import run_validation


def test_validation_is_seeded_and_structured():
    equity = pd.Series([100, 101, 100, 103, 104, 106], dtype=float)
    config = {
        "validation": {
            "monte_carlo": {"n_simulations": 20},
            "bootstrap": {"n_bootstrap": 20},
            "walk_forward": {"n_windows": 3},
        }
    }
    trades = [{"pnl": value, "entry_time": pd.Timestamp("2024-01-01")} for value in (1, -2, 3)]
    assert run_validation(config, equity, trades, seed=7) == run_validation(
        config, equity, trades, seed=7
    )
    result = run_validation(config, equity, trades, seed=7)
    assert result["monte_carlo"]["n_simulations"] == 20
    assert result["bootstrap"]["n_bootstrap"] == 20
    assert result["walk_forward"]["n_windows"] == 3


def test_backtest_writes_validation_artifact(tmp_path):
    from codex_trading.backtest.engines.global_equity import GlobalEquityEngine

    class Loader:
        def fetch(self, *_args, **_kwargs):
            index = pd.date_range("2024-01-01", periods=5)
            return {
                "TEST.US": pd.DataFrame(
                    {"open": [10, 11, 10, 12, 13], "close": [10, 11, 10, 12, 13]},
                    index=index,
                )
            }

    class Signals:
        def generate(self, data_map):
            return {code: pd.Series(1.0, index=frame.index) for code, frame in data_map.items()}

    config = {
        "codes": ["TEST.US"],
        "validation": {"monte_carlo": {"n_simulations": 5}},
    }
    GlobalEquityEngine(config).run_backtest(config, Loader(), Signals(), tmp_path)

    assert (tmp_path / "artifacts" / "validation.json").is_file()
