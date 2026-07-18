from codex_trading import __version__
from codex_trading.mcp.server import health_check


def test_version_is_available() -> None:
    assert __version__ == "0.1.0"


def test_mcp_health_contract() -> None:
    assert health_check() == {"status": "ok", "version": "0.1.0"}
