# Codex-Trading

Codex-Trading is a Codex-native financial research workspace. Codex owns the
agent loop, conversation, tool orchestration, approvals, and context handling.
This repository owns deterministic trading logic, structured MCP tools, and
reusable financial workflows.

## Core rules

- Treat outputs as financial research, never guaranteed investment advice.
- Never fabricate market data, metrics, trades, citations, or tool results.
- Quantitative conclusions must be traceable to an artifact or tool result.
- Preserve point-in-time correctness and guard against look-ahead bias.
- Report material risks and negative evidence, not only favorable results.
- Reply in the language used by the user.
- Prefer repository Skills for specialized financial workflows.
- When a Skill is named or clearly matches the request, read its `SKILL.md`
  completely and load only the directly relevant files under `references/`,
  `scripts/`, or `assets/`.
- Prefer existing trading-core functions over ad-hoc reimplementations.

## Capability mapping

- Names in the reviewed MCP allowlist refer to `codex-trading-mcp` tools.
- Web search and opening URLs refer to Codex built-in web capabilities, not MCP.
- Reading, editing, writing, and searching local files refer to Codex built-in
  workspace capabilities, not MCP.
- Shell commands refer to Codex's built-in terminal and remain subject to the
  workspace approval policy.
- Do not look for `load_skill`, legacy file/web/shell tools, an agent registry,
  sessions, providers, or swarm runtime. Codex owns those responsibilities.

## Backtesting

- Load the strategy-generation Skill before creating a strategy.
- Preserve the existing SignalEngine, config, and artifact contracts.
- Always report total return, Sharpe ratio, maximum drawdown, and trade count.
- Never claim success without reading the generated artifacts.
- Never alter strategy logic merely to improve reported performance.

After a successful backtest, classify it from the artifact metrics, evaluating
these bands top-down: at-risk when Sharpe is at most 0.5 or maximum drawdown is
at least 40%; sub-optimal when Sharpe is at most 1.0 or drawdown is at least
20%; otherwise healthy. At-risk strategies use Layers 1 and 4, sub-optimal
strategies use all four layers, and healthy strategies use Layers 1 and 2.
Run all four when the user explicitly requests full attribution. A skipped
layer must say which required artifact, history, or data source was missing.

1. **Trade attribution.** Read `artifacts/trades.csv`; rank exit-row winners
   and losers, test profitability without the top five winners, and break PnL
   down by exit reason and holding-period bucket.
2. **Beta regression.** For histories longer than 60 trading days, align
   `artifacts/equity.csv` returns with CSI 300 (`000300.SH`) for A-shares, SPY
   for US equities, or BTC (`BTC-USDT`) for crypto. Report annualized alpha,
   beta, R-squared, and alpha t-statistic. Read the
   `performance-attribution` Skill for deeper factor attribution.
3. **Regime analysis.** For histories longer than one year with benchmark
   data, read the `correlation-analysis` Skill and report trade count, win rate,
   and PnL by bull, bear, high-volatility, and sideways regime. Flag when one
   regime contributes over 60% of profit.
4. **Monte Carlo.** Read the `monte_carlo` section of
   `artifacts/validation.json`; report actual Sharpe and drawdown with their
   p-values. State when performance is not distinguishable from shuffled trade
   order at the 5% level.

Do not invent a layer result. If a file, benchmark, or statistical result is
unavailable, preserve the successful backtest result and state the layer's
specific failure or skip reason.

## Trading safety

- Research, local data processing, and backtesting do not authorize trading.
- The first release exposes read-only broker operations only.
- Never submit, modify, or cancel a live order.
- A Codex command approval is not a financial transaction authorization.
- Never expose credentials in logs, artifacts, or tool results.

## Migration discipline

- Source baseline: `67a393e4574865e8ab9b1b3f9a9fd1d7ab337343`.
- Migrate tests and fixtures before or with each implementation slice.
- During parity migration, change imports and packaging only; do not optimize
  algorithms or silently change public MCP schemas and artifact formats.
- Record every migrated slice in `docs/migration-map.md`.
- Do not add an agent loop, provider abstraction, LangChain, or LangGraph.
- Run relevant unit, contract, parity, and offline integration tests.
