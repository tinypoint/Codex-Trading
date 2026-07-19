from __future__ import annotations

import re

_REDACTED = "[REDACTED]"

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"(?i)(\bauthorization\s*[:=]\s*(?:bearer|basic)\s+)([^\s\"']+)"),
        rf"\1{_REDACTED}",
    ),
    (
        re.compile(
            r"(?i)\b((?:[a-z][a-z0-9_]*_)?(?:api_?key|token|secret|password))"
            r"(\s*=\s*)(?:\"[^\"]*\"|'[^']*'|[^\s;&|]+)"
        ),
        rf"\1\2{_REDACTED}",
    ),
    (
        re.compile(
            r"(?i)(--(?:api[-_]?key|(?:access-|refresh-|auth-)?token|"
            r"(?:client-)?secret|password)\b)(\s*=\s*|\s+)"
            r"(?:\"[^\"]*\"|'[^']*'|[^\s;&|]+)"
        ),
        rf"\1\2{_REDACTED}",
    ),
    (
        re.compile(r"(?i)(\b(?:https?|wss?)://[^\s/:@]+:)([^\s/@]+)(@)"),
        rf"\1{_REDACTED}\3",
    ),
    (
        re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
        _REDACTED,
    ),
    (
        re.compile(
            r"(?<![A-Za-z0-9_./-])"
            r"(?=[A-Za-z0-9_-]{32,}(?![A-Za-z0-9_-]))"
            r"(?=[A-Za-z0-9_-]*[A-Za-z])(?=[A-Za-z0-9_-]*\d)"
            r"[A-Za-z0-9_-]{32,}(?![A-Za-z0-9_-])"
        ),
        _REDACTED,
    ),
)


def redact_sensitive_text(text: str) -> str:
    """Remove common credentials while preserving surrounding command structure."""
    redacted = text
    for pattern, replacement in _PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted
