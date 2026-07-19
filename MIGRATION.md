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
| Web UI, App Server, FastAPI | Copy/adapt the research UI over the official Codex app-server; do not restore the Vibe harness |
| NautilusTrader | Defer until parity migration is complete |

## Phase status

| Phase | Scope | Status |
|---|---|---|
| 0 | Repository, governance, packaging, CI | Complete |
| 1 | Artifact and config contracts | Complete |
| 2 | Market data | Complete |
| 3 | Backtest | Complete |
| 4 | Factors and Alpha Zoo | Complete |
| 5 | Journal and Shadow Account | Complete |
| 6 | Read-only trading connectors | Complete |
| 7 | Trading MCP | Complete |
| 8 | Skills and AGENTS.md | Complete |
| 9 | Codex end-to-end acceptance | Complete |
| 10 | FastAPI/app-server adapter and migrated research UI | Complete |

## Phase 10 inventory

- FastAPI is a thin HTTP/SSE adapter over the official Codex app-server. Codex
  remains the sole owner of threads, turns, tools, approvals, and interruption.
- The migrated Agent page consumes normalized Codex events; it does not revive
  the legacy Vibe provider, session, context-builder, or agent-loop packages.
- Reports, Run Detail, completion cards, charts, source views, and real Pine
  artifacts use a bounded Runs API rooted at `CODEX_TRADING_RUNS_DIR` (default
  `runs/`). Bare run IDs, resolved-path containment, and symlink rejection are
  enforced on every artifact read.
- The MCP `backtest` result contract contains `run_dir` rather than `run_id`.
  The adapter derives an ID only after that returned directory is proven to be
  an existing direct child of the configured runs root with persisted metrics,
  and binds it to the exact Codex thread and turn. It never scans for the newest
  directory or attributes payloads from other tools.
- The browser bundle removes the former goal/swarm/provider/channel/upload and
  runner-control surfaces. Agent is now a direct projection of Codex
  thread/turn/SSE/tool/approval/run state; the retained research/report pages
  call the bounded Python domain APIs.
- The wheel embeds the production SPA. Playwright exercises the complete browser
  workflow against a deterministic JSONL app-server, while a separate smoke
  installs the wheel into an isolated environment and serves that embedded UI.
- GitHub Actions runs Python tests and lint, browser unit/build/E2E, release
  audit, package builds, and the isolated install smoke.

## Phase 3 compatibility notes

- Daily engines cover A-share, US/HK equity, crypto perpetuals, representative
  China/global futures contracts, and mixed-market routing with shared capital.
- Crypto funding and maintenance-margin liquidation follow the baseline's
  simplified model. They are research simulations, not exchange risk engines.
- Options preserve the Black-Scholes/Greeks, instruction-list, expiry,
  mark-to-market, and artifact contracts. American early exercise and IV-smile
  parameters remain compatibility gaps; configs using those parameters run as
  European/flat-IV simulations and must not be described as exact exchange
  replication.
- The five optimizer names and causal rolling contract are preserved. The
  default installation uses deterministic NumPy solvers; therefore
  mean-variance, risk-parity, max-diversification, and turnover-aware weights
  can differ numerically from the baseline's optional SciPy SLSQP solutions.
- Generated SignalEngine code runs in a child process with an import allowlist,
  scrubbed environment, timeout, file-size/open-file/CPU limits, and no inherited
  descriptors. This is defense in depth for generated research code, not a
  hostile-code OS sandbox: pandas/NumPy APIs can still access host-readable
  paths. Deployments accepting untrusted users must add a container or VM
  boundary.

## Phase 4 inventory

The bundled registry loads 461 factors without scan failures: Alpha101 (101),
GTJA191 (191), Qlib158-compatible (154), academic (11), and fundamental (4).
The built wheel contains all 467 zoo Python/package files and required license
notices; the current pure-Python wheel is approximately 0.6 MB compressed.
Generated formula modules are excluded from automatic Ruff reformatting so the
frozen formulas remain mechanically comparable to the migration source.

## Phase 5 inventory

- Broker journal parsing covers Tonghuashun, Eastmoney, Futu, and generic
  CSV/XLS/XLSX statements with normalized symbols, markets, sides, fees, and
  FIFO roundtrips.
- Behavioral analysis preserves profile, disposition-effect, overtrading,
  momentum-chasing, anchoring, and filtering contracts.
- Shadow Account preserves causal price features, rule extraction,
  persistence, generated SignalEngine/config artifacts, multi-market replay,
  delta-PnL attribution, research scanning, and eight-section HTML reporting.
- PDF and chart rendering remain optional. HTML is always emitted; no font is
  downloaded implicitly, and missing matplotlib/weasyprint degrades explicitly.
- Storage moved from `~/.vibe-trading` to `~/.codex-trading` and can be
  redirected with `CODEX_TRADING_HOME`.
- The migrated domain suite contains 130 deterministic journal/shadow tests;
  legacy BaseTool/agent-context discovery tests were intentionally removed and
  replaced by FastMCP contract coverage.

## Phase 6 inventory

- The profile registry covers IBKR, Robinhood, Tiger, Longbridge, Alpaca, OKX,
  Binance, Futu, Dhan, Shoonya, and Trading 212 across 35 baseline profiles.
- Every public profile is projected onto read-only capabilities. The service
  exposes connection checks, account, positions, open orders/executions,
  quotes, and history only; it has no place/cancel operation.
- Direct SDK order and cancel entrypoints are rebound to a fail-closed guard,
  and TAP forwarding rejects every method except GET/HEAD. This applies to
  paper and live profiles alike.
- Optional broker SDKs remain lazy imports. Missing SDKs, credentials, or local
  gateways produce explicit diagnostics; configuration snapshots redact
  secrets and private files use owner-only permissions.
- Remote OAuth MCP profiles are inventory records only. They return
  `external_mcp_required` because Codex owns remote MCP transport/OAuth; this
  core does not recreate the legacy MCP proxy/session harness.

## Phase 7 inventory

- `codex-trading-mcp` runs a FastMCP stdio server and the repository ships its
  project-local Codex configuration at `.codex/config.toml`.
- The server exposes health, normalized market data, journal/Shadow Account,
  and eight connector operations: inventory, local selection, check, account,
  positions, open orders/executions, quote, and history.
- Trading tool registration lives in a separate MCP domain module. Contract
  tests verify required/default fields, structured errors, profile selection,
  and that no submit/place/cancel/modify tool name is registered.
- Backtest, factor analysis, Black-Scholes option analysis, and OHLCV pattern
  recognition are registered as real domain implementations. The backtest keeps
  the isolated worker boundary and factor/pattern tools emit or consume concrete
  artifacts rather than placeholder responses.
- The read-only data surface additionally preserves fund flow, dragon-tiger,
  northbound flow, margin, block trades, shareholder count, lockup expiry,
  sectors, research reports, news, SEC filings, financial statements, options
  chains, stock profiles, market screening, symbol search, FRED, and iWenCai.
  Their provider clients and 175 offline characterization tests were migrated;
  FRED and iWenCai fail closed with their required environment variable named.
- `scripts/verify_mcp.py` validates the complete 37-tool inventory and the
  broker-write denylist without importing any agent/provider/session/channel
  package.

## Phase 8 inventory

- All 88 bundled finance Skills live under `.agents/skills/`. Their frontmatter
  is normalized to Codex's `name`/`description` contract; four SKILL files over
  32 KiB use a concise entrypoint plus `references/full-guide.md` so no trigger
  document crosses the context boundary.
- Legacy Skill loading, file/web/shell wrappers, provider/session paths, swarm,
  and unsupported research-tool references were translated to the reviewed
  37-tool MCP surface or explicitly named Codex built-in capabilities. QVeris
  and scheduled SDM runtime behavior are retained as incompatibility records,
  not pretend integrations.
- `scripts/validate_skills.py` enforces the 88-skill inventory, exact
  frontmatter, names/descriptions, 32 KiB limit, forbidden legacy references,
  local entrypoint links, and the shared MCP allowlist. All 88 Skills also pass
  the official `skill-creator` `quick_validate.py`; bundled Python scripts pass
  bytecode compilation.
- The concise root `AGENTS.md` owns research truthfulness, point-in-time and
  backtest controls, trading safety, Skill loading, capability mapping, and
  migration discipline without reintroducing an agent harness.

## Phase 9 acceptance

- Offline acceptance crosses the real FastMCP boundary for local SignalEngine
  backtests in A-share (`600519.SH`), US (`AAPL.US`), and crypto (`BTC-USDT`)
  scenarios. Each successful run emits metrics, equity, trades, and seeded
  Monte Carlo validation artifacts; the invalid-run scenario names the missing
  `signal_engine.py` contract instead of hiding the cause.
- Representative Alpha101 bench execution and the complete journal → Shadow
  profile → generated SignalEngine path run without network access. Read-only
  connector inventory succeeds, every profile reports `readonly`, and an
  unknown account profile returns an explicit structured error.
- The original prompt-only four-layer post-backtest attribution policy is
  preserved in Codex-native `AGENTS.md`: trade attribution, beta regression,
  regime analysis, and Monte Carlo, with routing thresholds and explicit skip
  reasons. It does not recreate the source ContextBuilder or agent loop.
- `scripts/audit_release.py` statically rejects legacy agent/provider/session/
  swarm imports or runtime packages, checks the exact 37-tool allowlist, denies
  broker-write MCP names, confirms all 88 Skills, and verifies Codex policy and
  MCP configuration entrypoints.
- The Phase 9 acceptance suite contains nine deterministic tests under
  `tests/acceptance/`; all external market and broker dependencies remain
  outside the default offline gate.
