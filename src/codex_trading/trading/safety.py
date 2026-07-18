from __future__ import annotations

from typing import NoReturn


def writes_disabled(*_args: object, **_kwargs: object) -> NoReturn:
    """Fail closed for every broker mutation in the first release."""
    raise PermissionError(
        "Codex-Trading first release is read-only; order placement and cancellation are disabled."
    )
