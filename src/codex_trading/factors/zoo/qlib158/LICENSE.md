# qlib158 zoo — license & attribution

This subpackage is a clean-room re-expression of the **Alpha158** feature set
defined by Microsoft's [`qlib`](https://github.com/microsoft/qlib) project.

- Upstream repo: https://github.com/microsoft/qlib
- Upstream license: Apache License, Version 2.0
- Pinned commit: `d5379c520f66a39953bad76234a7019a72796fd0`
- Pinned paths: `qlib/contrib/data/handler.py` (`Alpha158`) and
  `qlib/contrib/data/loader.py` (`Alpha158DL`)

Per-file headers in this directory must cite that commit and path.

Apache-2.0 §4 requires a copy of the License, prominent modification notices,
and retention of copyright/patent/trademark/attribution notices. This file,
the sibling `NOTICE`, and per-file headers form that attribution surface.

The mathematical formulas are factual arithmetic. The adapted work is the
curated Alpha158 catalogue, its selected feature/window combinations, and
canonical short names. Python implementations are rewritten on the
Codex-Trading wide-DataFrame operator surface and differ from upstream:

- Wide panels replace qlib expression trees.
- Pure `compute(panel)` functions replace the expression compiler/cache.
- Division uses `safe_div`.
- Negative-lag look-ahead is forbidden.

The four raw OPEN/HIGH/LOW/VWAP reference inputs remain intentionally omitted;
the migrated target catalogue is 9 K-bar plus 29 rolling features across five
windows, or 154 features. This notice is retained from Vibe-Trading baseline
`67a393e4574865e8ab9b1b3f9a9fd1d7ab337343`.

