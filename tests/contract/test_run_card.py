import hashlib
import json

from codex_trading.backtest.run_card import write_run_card


def test_run_card_hashes_artifacts_and_writes_markdown(tmp_path):
    (tmp_path / "artifacts").mkdir()
    artifact = tmp_path / "artifacts" / "metrics.csv"
    artifact.write_text("total_return\n0.1\n", encoding="utf-8")
    config = {"codes": ["AAPL.US"], "source": "local", "initial_cash": 100}

    card = write_run_card(tmp_path, config, {"total_return": 0.1, "nested": {}})

    assert card["schema_version"] == "0.1"
    assert card["metrics"] == {"total_return": 0.1}
    assert card["artifacts"][0]["sha256"] == hashlib.sha256(artifact.read_bytes()).hexdigest()
    assert (tmp_path / "run_card.md").is_file()
    assert json.loads((tmp_path / "run_card.json").read_text()) == card


def test_run_card_sanitizes_non_finite_metrics(tmp_path):
    card = write_run_card(tmp_path, {}, {"sharpe_ratio": float("nan")})

    assert card["metrics"]["sharpe_ratio"] is None
