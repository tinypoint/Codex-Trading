from __future__ import annotations

from typer.testing import CliRunner

from codex_trading.cli.main import _is_loopback_host, _is_valid_bind_host, app


def test_loopback_host_validation() -> None:
    assert _is_loopback_host("127.0.0.1")
    assert _is_loopback_host("::1")
    assert _is_loopback_host("localhost")
    assert not _is_loopback_host("0.0.0.0")
    assert not _is_loopback_host("192.168.1.10")
    assert not _is_loopback_host("example.com")


def test_bind_host_validation() -> None:
    assert _is_valid_bind_host("127.0.0.1")
    assert _is_valid_bind_host("0.0.0.0")
    assert _is_valid_bind_host("::")
    assert _is_valid_bind_host("server.internal")
    assert not _is_valid_bind_host("")
    assert not _is_valid_bind_host("https://example.com")
    assert not _is_valid_bind_host("bad host")


def _prepare_serve(tmp_path, monkeypatch) -> dict[str, object]:
    frontend_dist = tmp_path / "frontend" / "dist"
    frontend_dist.mkdir(parents=True)
    (frontend_dist / "index.html").write_text("<title>test</title>")
    monkeypatch.setenv("CODEX_TRADING_ROOT", str(tmp_path))
    monkeypatch.setenv("CODEX_TRADING_FRONTEND_DIST", str(frontend_dist))
    called: dict[str, object] = {}

    def fake_run(*args, **kwargs) -> None:
        called.update(kwargs)

    monkeypatch.setattr("uvicorn.run", fake_run)
    return called


def test_serve_defaults_to_loopback_without_warning(tmp_path, monkeypatch) -> None:
    called = _prepare_serve(tmp_path, monkeypatch)
    result = CliRunner().invoke(app, ["serve"])
    assert result.exit_code == 0
    assert called["host"] == "127.0.0.1"
    assert called["port"] == 8899
    assert "no HTTP authentication" not in result.output


def test_serve_allows_non_loopback_and_warns(tmp_path, monkeypatch) -> None:
    called = _prepare_serve(tmp_path, monkeypatch)
    result = CliRunner().invoke(app, ["serve", "--host", "0.0.0.0"])
    assert result.exit_code == 0
    assert called["host"] == "0.0.0.0"
    assert called["port"] == 8899
    assert "WARNING" in result.output
    assert "no HTTP authentication" in result.output
    assert "Codex, MCP tools, and approval controls" in result.output


def test_serve_rejects_invalid_host() -> None:
    result = CliRunner().invoke(app, ["serve", "--host", "https://example.com"])
    assert result.exit_code == 2
    assert "must be an IP address or a valid hostname" in result.output


def test_serve_fails_clearly_when_web_ui_is_missing(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("CODEX_TRADING_ROOT", str(tmp_path))
    monkeypatch.setenv("CODEX_TRADING_FRONTEND_DIST", str(tmp_path / "missing-ui"))
    result = CliRunner().invoke(app, ["serve"])
    assert result.exit_code == 2
    assert "Web UI build is missing" in result.output
    assert "make setup" in result.output
