# Migration map

All source paths are relative to the Vibe-Trading baseline commit
`67a393e4574865e8ab9b1b3f9a9fd1d7ab337343`.

| Source | Target | Type | Tests | Known differences | License |
|---|---|---|---|---|---|
| `LICENSE` | `LICENSE` | COPY | n/a | Adds Codex-Trading copyright | MIT |
| `NOTICE` | `NOTICE` | ADAPT | n/a | Paths point to the new package | MIT/attribution |
| `agent/backtest/` | `src/codex_trading/backtest/` | COPY/ADAPT | parity/backtest | Package imports only | MIT |
| `agent/src/factors/` | `src/codex_trading/factors/` | COPY/ADAPT | factors/parity | Package imports only | Mixed; retain subtree files |
| `agent/src/skills/` | `.agents/skills/` | ADAPT | skill validation | Codex-native tool references | MIT |
| `agent/src/swarm/presets/` | `presets/teams/` | DEFER/COPY | schema validation | No swarm runtime | MIT |
| `agent/src/agent/` | none | REPLACE | Codex E2E | Codex owns harness | MIT |
| `agent/src/providers/` | none | DROP | n/a | Codex only | MIT |
| `agent/src/channels/`, frontend | none | DROP | n/a | UI deferred | MIT |

