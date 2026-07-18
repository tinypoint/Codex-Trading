---
name: qveris
description: Explain the deferred QVeris paid-data integration and route research to supported free MCP tools. Use when a user asks for QVeris or a paid dataset unavailable from the current Codex-Trading release.
---
# QVeris compatibility record

QVeris is not exposed by the first-release 37-tool MCP allowlist. Do not invent
QVeris MCP calls, enable billing, or send credentials. Explain the limitation
and route ordinary work through `get_market_data`, `get_financial_statements`,
`get_sec_filings`, `get_stock_news`, `get_options_chain`, `get_macro_series`,
or Codex built-in web search as appropriate.

If premium coverage is essential, identify the missing dataset and ask the user
to configure an external provider or MCP explicitly. Treat the bundled
reference material as historical API context only, not as an available runtime.
