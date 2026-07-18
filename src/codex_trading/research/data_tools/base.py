from __future__ import annotations


class BaseTool:
    """Minimal compatibility base for mechanically migrated read-only tools."""

    name = ""
    description = ""
    parameters: dict[str, object] = {}
    repeatable = False
    is_readonly = True

    @classmethod
    def check_available(cls) -> bool:
        return True
