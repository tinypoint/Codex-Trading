# Codex-Trading

Codex-Trading equips Codex CLI with financial research workflows and
structured trading tools. It deliberately does not implement an agent loop.

The initial release focuses on high-fidelity migration of Vibe-Trading's
trading-domain behavior. Web UI, App Server, autonomous trading, and a
NautilusTrader replacement are deferred.

## Development

```bash
uv sync --extra dev
uv run pytest -m "not integration"
uv run ruff check .
```

See `docs/TECHNICAL_PLAN.md` and `MIGRATION.md`.

## Codex MCP

Copy `.codex/config.toml.example` into your Codex configuration and replace
the repository path, or run the server directly:

```bash
uv run codex-trading-mcp
```

The 37-tool surface contains market data, backtest/factor/options/pattern
research, flows/fundamentals/news/discovery, journal/Shadow Account, and
read-only broker queries. Run `uv run python scripts/verify_mcp.py` to inspect
and safety-check the registered tool inventory.

The repository also includes 88 Codex Skills under `.agents/skills`. Validate
their frontmatter, size, capability references, and legacy-runtime denylist
with `uv run python scripts/validate_skills.py`.

## Release acceptance

Run the deterministic Codex-to-MCP research workflows and the release-boundary
audit with:

```bash
uv run pytest tests/acceptance
uv run python scripts/audit_release.py
```

The acceptance suite covers A-share, US, and crypto SignalEngine backtests,
artifact and Monte Carlo output, Alpha Zoo bench, journal/Shadow codegen, and
read-only account queries. The audit verifies that no legacy agent loop,
provider/session/swarm runtime, or broker-write MCP tool entered the package.
