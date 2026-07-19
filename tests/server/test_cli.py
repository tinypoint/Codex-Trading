from __future__ import annotations

from typer.testing import CliRunner

from codex_trading.cli.main import _is_loopback_host, app


def test_loopback_host_validation() -> None:
    assert _is_loopback_host("127.0.0.1")
    assert _is_loopback_host("::1")
    assert _is_loopback_host("localhost")
    assert not _is_loopback_host("0.0.0.0")
    assert not _is_loopback_host("192.168.1.10")
    assert not _is_loopback_host("example.com")


def test_serve_rejects_non_loopback_before_starting_server() -> None:
    result = CliRunner().invoke(app, ["serve", "--host", "0.0.0.0"])
    assert result.exit_code == 2
    assert "non-loopback binding is disabled" in result.output


def test_serve_fails_clearly_when_web_ui_is_missing(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("CODEX_TRADING_ROOT", str(tmp_path))
    monkeypatch.setenv("CODEX_TRADING_FRONTEND_DIST", str(tmp_path / "missing-ui"))
    result = CliRunner().invoke(app, ["serve"])
    assert result.exit_code == 2
    assert "Web UI build is missing" in result.output
    assert "make setup" in result.output
