# Codex-Trading technical plan v0.1

Status: approved for implementation.

Repository: `/home/ubuntu/ws/Codex-Trading`

Migration source: `/home/ubuntu/ws/Vibe-Trading`

Frozen source baseline: `67a393e4574865e8ab9b1b3f9a9fd1d7ab337343`

## 1. Goal

Codex-Trading is a Codex-native financial research and trading-analysis
workspace. It does not implement an agent loop. It equips Codex with market
data, strategy-generation contracts, backtesting, factor research, options
analysis, trade-journal analysis, Shadow Account, portfolio/risk analysis,
read-only broker connections, reusable Skills, and structured MCP tools.

The first client is Codex CLI; the subsequent compatibility phase adds a
migrated Web research client through the official Codex app-server:

```text
Codex CLI
├── native thread, context, compaction, approval, shell and files
├── AGENTS.md
├── repository Skills
└── Trading MCP
        └── Python Trading Core
            ├── market data
            ├── backtest and artifacts
            ├── factors and research
            ├── journal and Shadow Account
            ├── portfolio and risk
            └── read-only broker connectors
```

## 2. Non-goals for the first release

- A custom agent loop, provider abstraction, or alternate model provider.
- LangChain or LangGraph compatibility.
- A custom session service or a replacement for the Codex app-server.
- IM channels, custom persistent memory, or a scheduling platform.
- Autonomous live execution or any order write operation.
- Replacing the baseline backtester with NautilusTrader.
- Refactoring financial algorithms while migrating them.

## 3. Architecture and boundaries

| Layer | Owns | Does not own |
|---|---|---|
| Codex | Agent loop, thread, context, orchestration, approvals | Financial correctness |
| `AGENTS.md` | Permanent project and safety rules | Detailed workflows |
| Skills | Reusable research and backtest workflows | Online data access |
| MCP | Structured tools and external-data boundaries | Conversation state |
| Trading Core | Deterministic financial logic | LLM calls |
| Artifacts | Inspectable, auditable results | Agent context |

Complex workflows belong in Skills. Tool schemas belong in MCP. Runtime state,
tool counts, current time, and session memory do not belong in `AGENTS.md`.

## 4. Technology

- Python 3.12.
- `uv` with a standard `pyproject.toml`; hatchling build backend.
- FastMCP pinned to a compatible major range.
- Pydantic v2 contracts.
- pandas and NumPy for baseline parity; scikit-learn (and its SciPy runtime)
  for Shadow extraction; DuckDB as an advanced-analysis extra.
- Typer for deterministic domain commands.
- pytest, Ruff, and later a type checker.
- Optional provider packages grouped by extras.

The server remains Python-only; TypeScript is confined to the React client.

## 5. Repository shape

```text
Codex-Trading/
├── AGENTS.md
├── .agents/skills/
├── .codex/config.toml
├── frontend/                 # migrated React/Vite Web UI
├── src/codex_trading/
│   ├── config/ and contracts/
│   ├── artifacts/
│   ├── market_data/
│   ├── backtest/
│   ├── factors/
│   ├── research/
│   ├── journal/
│   ├── shadow_account/
│   ├── portfolio/ and risk/
│   ├── trading/connectors/
│   ├── mcp/
│   ├── server/               # FastAPI + Codex app-server adapter
│   └── cli/
├── presets/teams/
├── tests/{unit,contract,parity,integration,fixtures}/
├── scripts/
└── docs/
```

## 6. Migration classification

### COPY

Migrate backtest engines/loaders/metrics/validation, factors, hypotheses,
Shadow Account, strategy storage, templates, fixtures, tests, and all
subtree license files with minimal mechanical path changes.

### ADAPT

Split the monolithic MCP server into domain tool modules. Extract useful
business execution from legacy `BaseTool` wrappers. Adapt domain CLI commands,
domain configuration, repository Skills, and valuable swarm preset YAML.

Allowed adaptation during parity work is limited to imports, namespace,
packaging, paths, MCP bindings, and removal of agent-harness dependencies.

### REPLACE

Codex replaces the legacy agent loop/context, provider layer, skill loader,
session, memory, file/shell/web tools, TUI, and approval harness.

### DEFER

Swarm execution, research goals, scheduling, autonomous live runner, broker
write operations, SDK automation, and NautilusTrader. The API server, Web UI,
and official Codex app-server integration moved into the active implementation
phase after the trading-domain migration completed.

### DROP

LangChain/LangGraph compatibility, other model providers, simulated provider
message classes, old message bus/SSE backend runtime, provider onboarding,
and channel integrations. The frontend store remains temporarily as a view
model behind the Codex event compatibility adapter.

## 7. MCP contract

The first transport is stdio and the executable is `codex-trading-mcp`.
Existing domain tool names and schemas remain stable wherever feasible,
including backtest, factor/options/pattern analysis, market and financial data,
screening, journal, Shadow Account, and read-only trading queries.

Codex-native file, web, Skill, session, and memory capabilities are not
re-exposed. Swarm and goal tools are deferred.

New normalized tools should use:

```json
{"status":"ok","data":{},"artifacts":[],"warnings":[]}
```

and structured error envelopes. Existing migrated tools retain their old
output until a compatibility adapter and parity tests permit normalization.

## 8. Skills and instructions

All useful baseline Skills migrate to `.agents/skills/`. Financial knowledge,
methods, risk rules, source notes, strategy procedures, and report templates
are retained. Calls to legacy `load_skill`, file, and shell tools are
mechanically translated to Codex-native instructions.

The root `AGENTS.md` remains concise: truthfulness, point-in-time correctness,
risk disclosure, backtest minimums, language, safety, migration discipline,
and test requirements. Detailed attribution and strategy workflows remain
Skills. Nested instruction files may be introduced only where scope requires.

## 9. Artifact compatibility

The first release preserves:

```text
<run_dir>/
├── config.json
├── code/signal_engine.py
├── artifacts/
│   ├── metrics.csv
│   ├── equity.csv
│   ├── trades.csv
│   ├── validation.json
│   └── ohlcv_*.csv
└── reports/
```

It also preserves the SignalEngine/generate contract, config fields, primary
CSV columns, metric semantics, run IDs, and template inputs. Parity tests
normalize timestamps, absolute paths, random IDs, and other nondeterminism.

## 10. Data and trading safety

The baseline fallback order and source names remain stable for A-share,
Hong Kong, US, crypto, futures, funds, macro, FX, and local sources. Network
tests are isolated from deterministic fixtures.

The first release permits broker connection checks, account/position/order
reads, quote snapshots, and history reads only. It exposes no submit, cancel,
modify, or autonomous live tool. Credentials must never appear in results or
logs. Future writes require an independent financial authorization layer,
allowlists, size/exposure/loss limits, idempotency, human confirmation,
kill-switch, and immutable audit trail.

## 11. Migration method

For every slice:

1. Copy or create characterization tests and fixtures.
2. Migrate implementation without algorithm changes.
3. Mechanically adjust imports and package paths.
4. Run original-equivalent tests.
5. Compare baseline and migrated output with explicit tolerances.
6. Record source, target, tests, differences, and license.
7. Commit the slice independently where useful.

Migration, refactoring, bug fixes, output changes, and optimization must not be
combined in one change.

## 12. Phases and acceptance

### Phase 0 — repository and governance

Independent Git repository, packaging, lock file, licenses/notices, migration
documents, CI-ready lint/tests, and no runtime dependency on the source tree.

### Phase 1 — artifacts and base contracts

Config models, run directories, artifact paths, JSON/CSV contracts, and common
errors load and round-trip against fixtures.

### Phase 2 — market data

Loader protocol, registry, automatic routing, fallback chains, local data, and
representative free sources. Offline tests pass and local mode fails closed
without network access.

### Phase 3 — backtest

Engines, runner, metrics, validation, optimizers, and SignalEngine contract.
Representative strategies produce schema-compatible metrics/equity/trades
within explicit numerical tolerance and fixed-seed validation is repeatable.

### Phase 4 — factors and Alpha Zoo

Operators, registry, zoo, bench runner, and all licenses. Counts/metadata,
look-ahead sentinels, and representative IC/formula goldens pass.

### Phase 5 — journal and Shadow Account

Broker statement parsing, behavior analysis, extracted strategy, Shadow
backtest, and reports pass representative fixtures.

### Phase 6 — read-only trading

Connector profiles and read methods work without exposing any write tool;
missing configuration is explicit and secrets are redacted.

### Phase 7 — Trading MCP

Modular stdio server, contract tests, and Codex configuration example. Codex
discovers expected tools without loading agent/provider/session/channel code.

### Phase 8 — Skills and AGENTS.md

All valid Skills migrate or have an explicit incompatibility record. Codex
discovers them, representative workflows resolve correct tools, and no legacy
Skill-loader MCP remains.

### Phase 9 — Codex end-to-end

Acceptance scenarios cover A-share, US, crypto, SignalEngine generation,
backtest, four-layer attribution, Alpha Zoo bench, journal, Shadow Account,
and read-only account queries. Successful results have artifacts; failures
state their cause; the legacy agent loop is never invoked.

## 13. Test and CI gates

Default offline gates:

```bash
uv sync --frozen
ruff check .
ruff format --check .
pytest -m "not integration"
pytest tests/parity
python scripts/verify_mcp.py
```

Network integration tests run separately with `pytest -m integration`.
MCP contract tests verify names, schemas, required fields, defaults, response
shape, errors, and behavior without credentials.

No change may add LangChain/LangGraph, provider abstraction, broker writes,
omit required package data/licenses, silently alter public schemas, or skip
failing tests to complete migration.

## 14. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Dynamic registry hides imports | Migrate by domain and execute characterization tests |
| Templates/YAML/notices omitted | Explicit package-data and license inventory |
| Network data changes | Fixture parity; separately marked integration tests |
| Skills reference old tools | Automated inventory and representative workflow checks |
| Mechanical imports change behavior | Small slices and separate commits |
| Random simulations drift | Fixed seeds and normalized nondeterministic fields |
| Documentation counts drift | Frozen commit filesystem is authoritative |
| Live write accidentally exposed | Explicit MCP allowlist and safety contract tests |
| Migration turns into refactor | No algorithm changes until parity is complete |

## 15. Definition of done

The repository installs independently, contains no source-tree references at
runtime, no custom agent loop/other provider/LangChain/LangGraph, uses Codex
CLI as its initial UI, starts a standalone Trading MCP, runs core research
tools and migrated Skills, passes representative market/backtest/factor/
journal/Shadow parity, supports read-only broker access, retains all required
licenses/notices, and does not require Web UI or App Server.

The first executable milestone is:

```text
Codex CLI
  → codex-trading MCP
  → local fixture
  → baseline-compatible backtest
  → metrics/equity/trades artifacts
```
