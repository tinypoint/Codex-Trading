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

