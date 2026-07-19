# Codex-Trading

Codex-Trading is a local-first financial research workbench powered by the
official Codex app-server. Codex owns threads, turns, tools, approvals, and the
agent loop; this repository supplies the trading MCP, Skills, persisted
backtests, a thin Python HTTP/SSE adapter, and a browser UI.

Broker integrations are read-only in this release.

## Quick start

Prerequisites: Python 3.12+, `uv`, Node.js 22+, and an installed Codex CLI.

```bash
make setup
CODEX_HOME="$PWD/.codex" codex login
make run
```

Open <http://127.0.0.1:8899>. Both the server and MCP subprocess use only the
repository-local `.codex` directory. Credentials, history, SQLite state, and
other runtime files are ignored; only `.codex/config.toml` belongs in source
control.

For a backend plus Vite development session:

```bash
make dev
```

The default bind address remains loopback-only. To expose the server on every
network interface (for example, on a trusted LAN), run:

```bash
CODEX_HOME="$PWD/.codex" uv run codex-trading serve --host 0.0.0.0 --port 8899
```

**Warning:** Codex-Trading has no HTTP authentication. A non-loopback bind
exposes Codex, MCP tools, and approval controls to every client that can reach
the server. Do not publish port 8899 to the internet; use a firewall, private
network, or an authenticated reverse proxy.

## Verify and package

```bash
make check       # Python, browser unit/build, audit, and fake app-server E2E
make package     # wheel/sdist plus isolated wheel install + SPA smoke
CODEX_HOME="$PWD/.codex" uv run python scripts/smoke_codex.py
```

The Playwright test uses a deterministic JSONL app-server fixture and never
calls a model. `smoke_codex.py` uses the real project-local Codex login when
available and otherwise prints the exact manual prerequisite.

See `docs/TECHNICAL_PLAN.md` and `MIGRATION.md` for architecture and provenance.

## Codex MCP

The chat surface follows the app-server lifecycle directly: a new message
starts a Codex turn, messages submitted while it is running steer that turn,
and Stop interrupts it. Command and file-change approvals are rendered as
sanitized, expiring cards and are restored after an SSE reconnect; unknown or
disconnected approval requests fail closed.

Backtest reports are read from `runs/` by default. Override that location with
`CODEX_TRADING_RUNS_DIR=/absolute/path` when the MCP process and HTTP server
share a different artifact root. The report API exposes:

- `GET /runs?limit=100`
- `GET /runs/{run_id}` with optional `chart_payload=summary` or
  `chart_symbol=...`
- `GET /runs/{run_id}/code`
- `GET /runs/{run_id}/pine`

The Web UI also exposes correlation research, Alpha Zoo list/detail and
bounded bench/compare jobs, and a read-only trading connector workbench. The
workbench can inspect connection status, account, positions, open orders and
executions, quotes, and history. It has no order submission/cancellation,
authorization, mandate, halt, or runner-control route. Settings is likewise a
read-only Codex/MCP/data-source status page; environment entries are booleans
and credential values never cross the API boundary.

Alpha job cancellation is cooperative. The UI receives a terminal state
immediately, but a market-data loader already executing in a Python thread
cannot be hard-killed; it continues to occupy its concurrency slot until it
returns. Server shutdown drains these workers only for a bounded interval and
then remains fail-closed while any underlying thread finishes.

Artifact reads are bounded and confined to a single direct child of the runs
root; path-shaped IDs and symlink escapes are rejected. A chat completion is
linked to a report only when the same Codex turn completed an exact successful
`backtest` MCP call and its returned `run_dir` is proven under that root. The
server never guesses the newest run directory.

The MCP server can also be run directly:

```bash
uv run codex-trading-mcp
```

The 37-tool surface contains market data, backtest/factor/options/pattern
research, flows/fundamentals/news/discovery, journal/counterfactual analysis, and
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
artifact and Monte Carlo output, Alpha Zoo bench, journal analysis, and
read-only account queries. The audit verifies that no legacy agent loop,
provider/session/swarm runtime, broker-write MCP tool, or broker-write HTTP
route entered the package.
