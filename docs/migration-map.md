# Migration map

All source paths are relative to the Vibe-Trading baseline commit
`67a393e4574865e8ab9b1b3f9a9fd1d7ab337343`.

| Source | Target | Type | Tests | Known differences | License |
|---|---|---|---|---|---|
| `LICENSE` | `LICENSE` | COPY | n/a | Adds Codex-Trading copyright | MIT |
| `NOTICE` | `NOTICE` | ADAPT | n/a | Paths point to the new package | MIT/attribution |
| `agent/backtest/` | `src/codex_trading/backtest/` | COPY/ADAPT | parity/backtest | Package imports only | MIT |
| `agent/src/factors/` | `src/codex_trading/factors/` | COPY/ADAPT | `tests/factors/` | Complete 461-factor registry; package imports adapted; bench accepts explicit panel instead of harness universe loader | Mixed; subtree notices retained |
| `agent/src/skills/` | `.agents/skills/` | ADAPT | skill validation | Codex-native tool references | MIT |
| `agent/src/swarm/presets/` | `presets/teams/` | DEFER/COPY | schema validation | No swarm runtime | MIT |
| `agent/src/agent/` | none | REPLACE | Codex E2E | Codex owns harness | MIT |
| `agent/src/providers/` | none | DROP | n/a | Codex only | MIT |
| `agent/src/channels/`, frontend | none | DROP | n/a | UI deferred | MIT |
| `agent/src/core/runner.py::_ARTIFACTS_SPEC` | `src/codex_trading/artifacts/contracts.py` | COPY/ADAPT | `tests/contract/test_artifacts.py` | Extracted from agent runner; columns and paths unchanged | MIT |
| `agent/backtest/validation.py::write_validation_json` | `src/codex_trading/artifacts/json_io.py` | COPY/ADAPT | `tests/contract/test_json.py` | Generalized name; strict JSON behavior preserved | MIT |
| baseline `config.json` contract | `src/codex_trading/contracts/config.py` | CHARACTERIZE | `tests/contract/test_config.py` | Permissive Pydantic v2 model retains extra fields | MIT |
| `agent/src/market_data.py` | `src/codex_trading/market_data/service.py` | COPY/ADAPT | `tests/parity/test_market_data.py` | Package import only | MIT |
| `agent/backtest/loaders/base.py` (protocol/validation boundary) | `src/codex_trading/market_data/loaders/base.py` | ADAPT | local loader tests | Cache/retry implementation remains a later slice | MIT |
| `agent/backtest/loaders/registry.py` | `src/codex_trading/market_data/loaders/registry.py` | COPY/ADAPT | `tests/contract/test_loader_registry.py` | Registry currently imports only migrated loaders | MIT |
| `agent/backtest/loaders/local_loader.py` | `src/codex_trading/market_data/loaders/local.py` | COPY/ADAPT | `tests/parity/test_local_loader.py` | Config home renamed to `.codex-trading`; algorithm preserved | MIT |
| `agent/backtest/models.py` | `src/codex_trading/backtest/models.py` | COPY | metrics parity tests | Dataclass fields unchanged | MIT |
| `agent/backtest/metrics.py` | `src/codex_trading/backtest/metrics.py` | COPY/ADAPT | `tests/parity/test_backtest_metrics.py` | Imports and typing modernized; formulas unchanged | MIT |
| `agent/mcp_server.py::get_market_data` | `src/codex_trading/mcp/server.py::get_market_data` | COPY/ADAPT | `tests/contract/test_mcp_market_data.py` | Tool name, parameters, defaults, and string JSON return preserved | MIT |
| `agent/backtest/engines/base.py::_align` | `src/codex_trading/backtest/engines/base.py::align_signals` | COPY/ADAPT | `tests/parity/test_backtest_runner.py` | Next-bar-open shift, clipping, fill limit, and gross normalization preserved | MIT |
| `agent/backtest/engines/base.py` execution/artifacts | `src/codex_trading/backtest/engines/base.py` | ADAPT | `tests/parity/test_backtest_runner.py` | Package paths and isolated worker boundary differ; next-bar-open and artifacts retained | MIT |
| `agent/backtest/engines/global_equity.py` | `src/codex_trading/backtest/engines/global_equity.py` | COPY/ADAPT | runner parity test | US/HK fee, lot, and slippage defaults preserved | MIT |
| `agent/backtest/runner.py` and generated SignalEngine loading | `src/codex_trading/backtest/{runner,worker}.py` | ADAPT | `tests/parity/test_backtest_runner.py` | Child process, allowlisted imports, scrubbed env, resource limits; not a hostile-code OS sandbox | MIT |
| `agent/backtest/engines/china_a.py` | `src/codex_trading/backtest/engines/china_a.py` | COPY/ADAPT | `tests/parity/test_market_engines.py` | A-share direction, T+1, limits, lots, fees, and slippage retained | MIT |
| `agent/backtest/engines/crypto.py`, `_market_hooks.py` | `src/codex_trading/backtest/engines/{crypto,market_hooks}.py` | COPY/ADAPT | `tests/parity/test_advanced_engines.py` | Simplified funding slots and tiered maintenance liquidation retained | MIT |
| `agent/backtest/engines/{futures_base,china_futures,global_futures,composite}.py` | matching target engine modules | COPY/ADAPT | `tests/parity/test_advanced_engines.py` | Representative contract tables migrated; unknown products retain baseline defaults | MIT |
| `agent/backtest/engines/options_portfolio.py` | matching target module | COPY/ADAPT | `tests/parity/test_options_portfolio.py` | European/flat-IV core retained; American early exercise and configured IV smile deferred | MIT |
| `agent/backtest/optimizers/` | `src/codex_trading/backtest/optimizers/` | COPY/ADAPT | `tests/parity/test_optimizers.py` | Same names/causal contract; deterministic NumPy solutions can differ from optional SciPy SLSQP | MIT |
| `agent/backtest/validation.py` | `src/codex_trading/backtest/validation.py` | COPY/ADAPT | `tests/parity/test_validation.py` | Seeded Monte Carlo/bootstrap/walk-forward contracts retained | MIT |
| `agent/backtest/run_card.py` | `src/codex_trading/backtest/run_card.py` | COPY/ADAPT | `tests/contract/test_run_card.py` | Core JSON/Markdown, config/strategy/artifact hashes retained; IRR artifact refs deferred | MIT |
| `agent/src/factors/base.py` | `src/codex_trading/factors/base.py` | COPY/ADAPT | `tests/factors/test_base.py` | NumPy backend used directly; causal/NaN/inf contracts preserved | MIT |
| `agent/src/factors/zoo/qlib158/{LICENSE.md,NOTICE}` | matching target subtree | COPY/ADAPT | notice inventory | Codex-Trading modification and source baseline recorded | Apache-2.0 attribution |
| `agent/src/factors/registry.py` | `src/codex_trading/factors/registry.py` | COPY/ADAPT | registry/inventory/lookahead tests | Module namespace changed; AST metadata loading and lazy compute retained | MIT |
| `agent/src/factors/zoo/{alpha101,gtja191,qlib158,academic,fundamental}` | matching target zoos | COPY/ADAPT | 23 formula goldens, 461-factor lookahead sentinel | All 461 registered formulas migrated; per-zoo license files retained | Mixed; see subtree files |
| `agent/src/factors/factor_analysis_core.py`, `bench_runner.py` | `src/codex_trading/factors/{analysis,bench}.py` | ADAPT | `tests/factors/test_bench.py` | IC/IR/category schemas retained; accepts an explicit panel because harness-owned universe tools are not migrated | MIT |
| `agent/src/tools/{backtest,factor_analysis,options_pricing,pattern}_tool.py` | `src/codex_trading/{research,factors/report.py}`, `src/codex_trading/mcp/research.py` | COPY/ADAPT | `tests/contract/test_mcp_research.py` | BaseTool wrappers removed; isolated runner and concrete CSV/OHLCV artifact contracts retained | MIT |
| 18 read-only flow/fundamental/news/discovery tools and shared provider clients | `src/codex_trading/research/{data_tools,data_clients}/`, `src/codex_trading/mcp/data.py` | COPY/ADAPT | `tests/data_tools/`, `tests/contract/test_mcp_data.py` | Agent BaseTool/config accessor replaced by a minimal read-only compatibility boundary and direct environment lookup; 175 offline characterization tests retained | MIT |
| `agent/src/tools/trade_journal_parsers.py` | `src/codex_trading/journal/parsers.py` | COPY/ADAPT | `tests/test_trade_journal.py` | Package namespace only | MIT |
| `agent/src/tools/trade_journal_tool.py` domain functions | `src/codex_trading/journal/analysis.py` | ADAPT | `tests/test_trade_journal.py` | Drops BaseTool and harness path helper; optional explicit allowed-root boundary added | MIT |
| `agent/src/shadow_account/` | `src/codex_trading/shadow_account/` | COPY/ADAPT | `tests/test_shadow_account.py`, `tests/test_shadow_scanner.py`, `tests/test_shadow_codegen_security.py` | Package paths adapted; storage root renamed; generated strategy executes through isolated Codex-Trading runner | MIT |
| `agent/src/tools/shadow_account_tool.py` contracts | `src/codex_trading/mcp/server.py` journal/shadow tools | ADAPT | `tests/contract/test_mcp_shadow.py` | BaseTool wrappers replaced by FastMCP; response envelopes and public tool names retained | MIT |
| baseline mixed-market `source=auto` routing | `src/codex_trading/market_data/loaders/auto.py` | ADAPT | backtest + shadow tests | Explicit mixed-symbol loader composes the migrated fallback registry | MIT |
| `agent/src/trading/types.py`, connector `profiles.py` | `src/codex_trading/trading/{types,profiles}.py`, connector profiles | COPY/ADAPT | `tests/test_trading_readonly.py` | All 35 public profiles projected to read-only capabilities; runtime root renamed | MIT |
| `agent/src/trading/service.py` read operations | `src/codex_trading/trading/service.py` | ADAPT | `tests/test_trading_readonly.py`, `tests/test_ibkr_local.py` | Account/positions/orders/quote/history retained; place/cancel/runner/mandate paths dropped | MIT |
| direct SDK connectors and IBKR local bridge | `src/codex_trading/trading/connectors/` | COPY/ADAPT | trading/credential tests | Optional SDK imports retained; direct write entrypoints rebound to a fail-closed guard; remote MCP proxy replaced by explicit Codex configuration guidance | MIT |
| `agent/src/trading/tap_forward.py` | `src/codex_trading/trading/tap_forward.py` | ADAPT | read-only safety tests | Credential-isolated reads retained; non-GET/HEAD forwarding denied | MIT |
| `agent/src/tools/trading_connector_tool.py` read contracts | `src/codex_trading/mcp/trading.py` | ADAPT | `tests/contract/test_mcp_trading.py` | BaseTool wrappers replaced by modular FastMCP registration; broker writes omitted; profile selection mutates local config only | MIT |
| `agent/mcp_server.py` trading exposure | `src/codex_trading/mcp/server.py`, `.codex/config.toml.example` | ADAPT | MCP contract tests, `scripts/verify_mcp.py` | stdio FastMCP retained; Codex owns remote MCP/OAuth and the agent harness is absent | MIT |
| `agent/src/skills/` (88 bundled Skills) | `.agents/skills/` | COPY/ADAPT | `tests/contract/test_skills.py`, `scripts/validate_skills.py`, Codex `quick_validate.py` | Frontmatter normalized; legacy wrappers/runtime references mapped to 37 MCP tools or explicit Codex built-ins; four oversized entrypoints split to direct references | MIT |
| baseline agent system policy and Skill loading guidance | `AGENTS.md` | REWRITE | Skill audit and Phase 9 acceptance | Concise Codex-native policy; no provider/session/swarm/agent-loop runtime | MIT |
| `_SYSTEM_PROMPT` post-backtest attribution guidance | `AGENTS.md` Backtesting section | REWRITE | `tests/acceptance/test_release_audit.py` | Four conditional analysis layers retained as Codex instructions; `ContextBuilder` and `load_skill` runtime dropped | MIT |
| baseline end-to-end domain workflows | `tests/acceptance/test_research_workflows.py` | CHARACTERIZE | Phase 9 acceptance | Deterministic local fixtures cross FastMCP; external broker/network success is kept in optional integration tests | MIT |
| none (migration release gate) | `src/codex_trading/audit.py`, `scripts/audit_release.py` | NEW | `tests/acceptance/test_release_audit.py` | Static boundary audit supplements, rather than replaces, runtime tests | MIT |
