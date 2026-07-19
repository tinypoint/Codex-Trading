from __future__ import annotations

import ipaddress
import re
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


def _is_valid_bind_host(host: str) -> bool:
    """Accept IP literals and syntactically valid DNS hostnames."""
    if not host or host != host.strip() or len(host) > 253:
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        labels = host.removesuffix(".").split(".")
        return all(
            label
            and len(label) <= 63
            and re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?", label)
            for label in labels
        )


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
    if not _is_valid_bind_host(host):
        raise typer.BadParameter(
            "must be an IP address or a valid hostname",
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
    if not _is_loopback_host(host):
        typer.secho(
            "WARNING: Codex-Trading has no HTTP authentication. "
            f"Binding to {host}:{port} exposes Codex, MCP tools, and approval controls "
            "to every client that can reach this server.",
            fg=typer.colors.YELLOW,
            bold=True,
            err=True,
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
