from __future__ import annotations

import ipaddress
from pathlib import Path

import typer

from codex_trading import __version__

app = typer.Typer(help="Deterministic trading-domain commands for Codex.")


def _is_loopback_host(host: str) -> bool:
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@app.command()
def version() -> None:
    """Print the installed package version."""
    typer.echo(__version__)


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", help="Interface to bind."),
    port: int = typer.Option(8899, min=1, max=65535, help="Port to bind."),
    reload: bool = typer.Option(False, "--reload", help="Reload on Python source changes."),
) -> None:
    """Serve the Codex-backed API and the production Web UI."""
    if not _is_loopback_host(host):
        raise typer.BadParameter(
            "non-loopback binding is disabled until HTTP authentication is implemented",
            param_hint="--host",
        )
    from codex_trading.server.settings import ServerSettings

    frontend_dist = ServerSettings.from_environment().frontend_dist
    if not (frontend_dist / "index.html").is_file():
        raise typer.BadParameter(
            "Web UI build is missing. From a source checkout run `make setup` "
            "(or `npm ci && npm run build` in frontend/) before serving. "
            f"Expected: {Path(frontend_dist) / 'index.html'}",
            param_hint="serve",
        )
    import uvicorn

    uvicorn.run(
        "codex_trading.server.app:create_app",
        factory=True,
        host=host,
        port=port,
        reload=reload,
    )


if __name__ == "__main__":
    app()
