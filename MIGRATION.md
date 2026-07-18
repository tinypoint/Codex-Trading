# Migration

Source repository: `/home/ubuntu/ws/Vibe-Trading` (read-only reference)

Frozen source commit: `67a393e4574865e8ab9b1b3f9a9fd1d7ab337343`

## Policy

The migration is behavior-first. Each slice copies characterization tests and
fixtures, migrates implementation, performs mechanical import adaptation, and
then runs parity checks. Algorithm corrections and architecture improvements
must be separate, later changes.

## Decisions

| Area | Decision |
|---|---|
| Agent loop, providers, sessions | Replace with Codex; do not migrate |
| Market data, backtest, factors | Copy/adapt with parity |
| Tools | Preserve domain logic; expose through FastMCP |
| Skills | Migrate to `.agents/skills/` and mechanically adapt |
| Swarm | Defer runtime; retain useful preset YAML |
| Trading connectors | Read-only in the initial release |
| Web UI, App Server, FastAPI | Defer |
| NautilusTrader | Defer until parity migration is complete |

## Phase status

| Phase | Scope | Status |
|---|---|---|
| 0 | Repository, governance, packaging, CI | Complete |
| 1 | Artifact and config contracts | Complete |
| 2 | Market data | In progress (core + local loader complete) |
| 3 | Backtest | In progress (local US/HK executable slice complete) |
| 4 | Factors and Alpha Zoo | In progress (operator surface complete) |
| 5 | Journal and Shadow Account | Pending |
| 6 | Read-only trading connectors | Pending |
| 7 | Trading MCP | Pending |
| 8 | Skills and AGENTS.md | Pending |
| 9 | Codex end-to-end acceptance | Pending |
