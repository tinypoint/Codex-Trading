from __future__ import annotations

from pathlib import Path

from codex_trading.audit import run_release_audit


def test_release_audit_proves_codex_native_boundary() -> None:
    root = Path(__file__).resolve().parents[2]
    report = run_release_audit(root)

    assert report["status"] == "ok", report["failures"]
    assert set(report["checks"]) == {
        "broker_writes",
        "codex_policy",
        "frontend_harness",
        "mcp_inventory",
        "runtime_imports",
        "runtime_layout",
        "skills",
        "trading_http_writes",
        "tracked_secrets",
    }


def test_agents_policy_defines_all_four_post_backtest_layers() -> None:
    policy = (Path(__file__).resolve().parents[2] / "AGENTS.md").read_text(encoding="utf-8")
    for expected in (
        "Trade attribution",
        "Beta regression",
        "Regime analysis",
        "Monte Carlo",
        "performance-attribution",
        "correlation-analysis",
    ):
        assert expected in policy
    assert "specific failure or skip reason" in policy
