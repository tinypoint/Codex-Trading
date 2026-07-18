from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / ".agents" / "skills"
MAX_SKILL_BYTES = 32 * 1024

TEXT_SUFFIXES = {".md", ".py", ".sh", ".yaml", ".yml", ".json", ".toml", ".txt"}

GENERAL_REPLACEMENTS = {
    "Vibe-Trading": "Codex-Trading",
    "vibe-trading-ai": "codex-trading",
    "~/.vibe-trading": "~/.codex-trading",
    "agent/src/skills/": ".agents/skills/",
    "src/skills/": ".agents/skills/",
    "src.factors.registry": "codex_trading.factors.registry",
    "backtest.loaders.sec_edgar_client": "codex_trading.research.data_clients.sec_edgar_client",
    "backtest.loaders.yahoo_client": "codex_trading.research.data_clients.yahoo_client",
    "backtest.loaders.registry": "codex_trading.market_data.loaders.registry",
    "backtest.loaders.eastmoney_client": "codex_trading.research.data_clients.eastmoney_client",
    "backtest.loaders._http": "codex_trading.research.data_clients._http",
    "from backtest.loaders import yahoo_client": (
        "from codex_trading.research.data_clients import yahoo_client"
    ),
    "backtest.runner": "codex_trading.backtest.runner",
    "src.tools.": "codex_trading.research.data_tools.",
    "options_pricing": "analyze_options",
    "alpha_bench": "factor_analysis",
    "run_swarm": "Codex task decomposition",
    "financial_rigor": "explicit financial arithmetic and cross-source validation",
    "report_audit": "direct report arithmetic and citation audit",
    "sdm_register": "record artifact metadata in the local research registry",
    "sdm_status": "read or update the local research registry",
    "sdm_decay_scan": "run the explicit decay-scan workflow",
    "create_hypothesis": "create a local hypothesis record",
    "generate_backtest_config": "write a backtest config with Codex local file capabilities",
    "scaffold_signal_engine": "write a SignalEngine skeleton with Codex local file capabilities",
    "link_autopilot_backtest": "record backtest artifacts in the local hypothesis record",
    "alpha_zoo": "inspect the bundled factor Registry locally",
    "start_research_goal": "start Codex built-in goal tracking",
    "get_research_goal": "inspect the current Codex goal",
    "add_goal_evidence": "record evidence in the Codex goal",
    "update_research_goal_status": "update the Codex goal status",
    "standard tool registry": "Codex tool surface",
    "agent tool": "MCP tool",
    "Agent tool": "MCP tool",
    "agent/CLI tool": "MCP tool",
    "agent/swarm": "Codex",
    "agent's read_url tool": "Codex web capability",
    "agent/src/agent/context.py": "Codex context handling",
    "agent/src/tools/social_media_tool.py": "the social-media workflow in this guide",
}

MARKDOWN_REPLACEMENTS = {
    "`web_search`": "Codex built-in web search",
    "`read_url`": "Codex built-in web open",
    "`read_document`": "Codex built-in local document inspection",
    "`read_file`": "Codex built-in local file read",
    "`write_file`": "Codex built-in local file write",
    "`edit_file`": "Codex built-in local file edit",
    "`bash`": "Codex built-in shell",
}


def _frontmatter(text: str, folder: str) -> tuple[dict[str, object], str]:
    if not text.startswith("---\n"):
        return {
            "name": folder,
            "description": f"Use the {folder} financial research workflow.",
        }, text
    end = text.find("\n---\n", 4)
    if end < 0:
        raise ValueError(f"{folder}: unterminated frontmatter")
    raw = text[4:end]
    try:
        metadata = yaml.safe_load(raw) or {}
    except yaml.YAMLError:
        metadata = {}
        for line in raw.splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            metadata[key.strip()] = value.strip().strip("\"'")
    if not isinstance(metadata, dict):
        raise ValueError(f"{folder}: frontmatter must be a mapping")
    return metadata, text[end + 5 :]


def _adapt_text(text: str, *, markdown: bool) -> str:
    for old, new in GENERAL_REPLACEMENTS.items():
        text = text.replace(old, new)
    if markdown:
        for old, new in MARKDOWN_REPLACEMENTS.items():
            text = text.replace(old, new)
        text = re.sub(r"load_skill\([\"']([a-z0-9-]+)[\"']\)", r"use `$\1`", text)
        text = re.sub(r"\bweb_search\b", "Codex built-in web search", text)
        text = re.sub(r"\bread_url\b", "Codex built-in web open", text)
        text = re.sub(r"\bread_document\b", "Codex built-in local document inspection", text)
        text = re.sub(r"\bread_file\b", "Codex built-in local file read", text)
        text = re.sub(r"\bwrite_file\b", "Codex built-in local file write", text)
        text = re.sub(r"\bedit_file\b", "Codex built-in local file edit", text)
        text = re.sub(r"\bbash\(", "Codex built-in shell (`", text)
        text = text.replace(
            "via Codex task decomposition", "through explicit Codex task decomposition"
        )
    return text


def _normalize_skill(skill_dir: Path) -> None:
    path = skill_dir / "SKILL.md"
    metadata, body = _frontmatter(path.read_text(encoding="utf-8"), skill_dir.name)
    description = str(metadata.get("description") or f"Use the {skill_dir.name} workflow.").strip()
    description = _adapt_text(description, markdown=True)
    body = _adapt_text(body, markdown=True).strip() + "\n"
    body = body.replace(f"({skill_dir.name}/references/", "(references/")
    body = body.replace(f"({skill_dir.name}/scripts/", "(scripts/")
    frontmatter = yaml.safe_dump(
        {"name": skill_dir.name, "description": description},
        allow_unicode=True,
        sort_keys=False,
        width=4096,
    )
    header = f"---\n{frontmatter}---\n"
    content = header + body
    if len(content.encode("utf-8")) > MAX_SKILL_BYTES:
        references = skill_dir / "references"
        references.mkdir(exist_ok=True)
        guide = references / "full-guide.md"
        guide.write_text(body, encoding="utf-8")
        content = (
            header
            + "\n# Workflow guide\n\n"
            + "Read [the full guide](references/full-guide.md) before executing this workflow. "
            + "Use only the MCP tools and Codex built-in capabilities named there, preserve the "
            + "research controls, and report unavailable external dependencies explicitly.\n"
        )
    path.write_text(content, encoding="utf-8")


def main() -> None:
    skill_dirs = sorted(path for path in SKILLS.iterdir() if path.is_dir())
    if len(skill_dirs) != 88:
        raise SystemExit(f"expected 88 skill directories, found {len(skill_dirs)}")
    for skill_dir in skill_dirs:
        _normalize_skill(skill_dir)
    for path in SKILLS.rglob("*"):
        if (
            not path.is_file()
            or path.name == "SKILL.md"
            or path.suffix.lower() not in TEXT_SUFFIXES
        ):
            continue
        text = path.read_text(encoding="utf-8")
        text = _adapt_text(text, markdown=path.suffix.lower() == ".md")
        skill_name = path.relative_to(SKILLS).parts[0]
        text = text.replace(f"({skill_name}/references/", "(references/")
        text = text.replace(f"({skill_name}/scripts/", "(scripts/")
        path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
