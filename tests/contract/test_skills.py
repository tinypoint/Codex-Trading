from __future__ import annotations

import importlib.util
from pathlib import Path


def test_all_codex_skills_pass_repository_audit() -> None:
    root = Path(__file__).parents[2]
    script = root / "scripts" / "validate_skills.py"
    spec = importlib.util.spec_from_file_location("validate_skills", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert module.validate_skills(root / ".agents" / "skills") == []
