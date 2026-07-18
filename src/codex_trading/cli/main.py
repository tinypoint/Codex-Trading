from __future__ import annotations

import typer

from codex_trading import __version__

app = typer.Typer(help="Deterministic trading-domain commands for Codex.")


@app.command()
def version() -> None:
    """Print the installed package version."""
    typer.echo(__version__)


if __name__ == "__main__":
    app()
