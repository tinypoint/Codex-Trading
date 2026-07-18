from __future__ import annotations

import re
from pathlib import Path

import yaml

from codex_trading.mcp.allowlist import EXPECTED_TOOLS

ROOT = Path(__file__).resolve().parents[1]
SKILLS_ROOT = ROOT / ".agents" / "skills"
EXPECTED_SKILL_COUNT = 88
MAX_SKILL_BYTES = 32 * 1024
NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

FORBIDDEN_PATTERNS = {
    "legacy skill loader": re.compile(r"\bload_skill\b"),
    "legacy swarm": re.compile(r"\brun_swarm\b|\bswarm runtime\b", re.IGNORECASE),
    "legacy source path": re.compile(r"agent/src|src/skills|~?/\.vibe-trading"),
    "legacy Python package": re.compile(r"\b(?:from|import)\s+(?:src|backtest)(?:\.|\s)"),
    "legacy provider/session package": re.compile(r"src\.(?:providers|agent|session)"),
    "legacy CLI command": re.compile(r"\bvibe-trading\s+(?:serve|data|chat|init)\b"),
}

LEGACY_TOOL_NAMES = {
    "add_goal_evidence",
    "alpha_bench",
    "alpha_zoo",
    "create_hypothesis",
    "edit_file",
    "financial_rigor",
    "generate_backtest_config",
    "get_research_goal",
    "link_autopilot_backtest",
    "list_skills",
    "load_skill",
    "options_pricing",
    "qveris_execute",
    "qveris_inspect",
    "qveris_search",
    "read_document",
    "read_file",
    "read_url",
    "report_audit",
    "run_swarm",
    "scaffold_signal_engine",
    "sdm_decay_scan",
    "sdm_register",
    "sdm_status",
    "start_research_goal",
    "update_research_goal_status",
    "web_search",
    "write_file",
}

TEXT_SUFFIXES = {".md", ".py", ".sh", ".yaml", ".yml", ".json", ".toml", ".txt"}
LINK_PATTERN = re.compile(r"\[[^]]*]\(([^)]+)\)")


def _parse_skill(path: Path) -> tuple[dict[str, object], str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise ValueError("missing YAML frontmatter")
    end = text.find("\n---\n", 4)
    if end < 0:
        raise ValueError("unterminated YAML frontmatter")
    metadata = yaml.safe_load(text[4:end])
    if not isinstance(metadata, dict):
        raise ValueError("frontmatter must be a mapping")
    return metadata, text[end + 5 :]


def _validate_links(path: Path, text: str) -> list[str]:
    errors: list[str] = []
    for raw_target in LINK_PATTERN.findall(text):
        target = raw_target.split("#", 1)[0].strip().strip("<>")
        if not target or target.startswith(("http://", "https://", "mailto:", "data:")):
            continue
        if any(marker in target for marker in ("{", "}", "*", "(")):
            continue
        relative = path.relative_to(SKILLS_ROOT)
        skill_root = SKILLS_ROOT / relative.parts[0]
        candidates = ((path.parent / target).resolve(), (skill_root / target).resolve())
        if not any(candidate.exists() for candidate in candidates):
            errors.append(f"{path.relative_to(ROOT)}: broken local link {raw_target!r}")
    return errors


def validate_skills(skills_root: Path = SKILLS_ROOT) -> list[str]:
    errors: list[str] = []
    skill_dirs = sorted(path for path in skills_root.iterdir() if path.is_dir())
    if len(skill_dirs) != EXPECTED_SKILL_COUNT:
        errors.append(f"expected {EXPECTED_SKILL_COUNT} skills, found {len(skill_dirs)}")

    for skill_dir in skill_dirs:
        skill_file = skill_dir / "SKILL.md"
        if not skill_file.is_file():
            errors.append(f"{skill_dir.name}: missing SKILL.md")
            continue
        size = skill_file.stat().st_size
        if size > MAX_SKILL_BYTES:
            errors.append(f"{skill_dir.name}: SKILL.md is {size} bytes (limit {MAX_SKILL_BYTES})")
        try:
            metadata, body = _parse_skill(skill_file)
        except (OSError, UnicodeError, ValueError, yaml.YAMLError) as exc:
            errors.append(f"{skill_dir.name}: {exc}")
            continue
        if set(metadata) != {"name", "description"}:
            errors.append(
                f"{skill_dir.name}: frontmatter keys must be name/description, "
                f"got {sorted(metadata)}"
            )
        name = metadata.get("name")
        description = metadata.get("description")
        if name != skill_dir.name or not isinstance(name, str) or not NAME_PATTERN.fullmatch(name):
            errors.append(f"{skill_dir.name}: invalid or mismatched name {name!r}")
        if not isinstance(description, str) or not description.strip():
            errors.append(f"{skill_dir.name}: description must be non-empty text")
        elif len(description) > 1024:
            errors.append(f"{skill_dir.name}: description exceeds 1024 characters")
        if not body.strip():
            errors.append(f"{skill_dir.name}: SKILL.md body is empty")

    for path in skills_root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeError as exc:
            errors.append(f"{path.relative_to(ROOT)}: not UTF-8 ({exc})")
            continue
        for label, pattern in FORBIDDEN_PATTERNS.items():
            if match := pattern.search(text):
                line = text.count("\n", 0, match.start()) + 1
                errors.append(f"{path.relative_to(ROOT)}:{line}: {label}: {match.group(0)!r}")
        for name in sorted(LEGACY_TOOL_NAMES):
            if match := re.search(rf"\b{re.escape(name)}\b", text):
                line = text.count("\n", 0, match.start()) + 1
                errors.append(
                    f"{path.relative_to(ROOT)}:{line}: unsupported tool reference {name!r}"
                )
        errors.extend(_validate_links(path, text) if path.name == "SKILL.md" else [])

    if len(EXPECTED_TOOLS) != 37:
        errors.append(f"reviewed MCP allowlist must contain 37 tools, got {len(EXPECTED_TOOLS)}")
    return errors


def main() -> None:
    errors = validate_skills()
    if errors:
        print("Skill validation failed:")
        print("\n".join(f"- {error}" for error in errors))
        raise SystemExit(1)
    print(
        f"Skill validation passed: {EXPECTED_SKILL_COUNT} skills, {len(EXPECTED_TOOLS)} MCP tools"
    )


if __name__ == "__main__":
    main()
