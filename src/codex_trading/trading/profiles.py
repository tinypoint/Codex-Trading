"""Trading connector profile registry and selected-profile storage."""

from __future__ import annotations

import json
from pathlib import Path

from codex_trading.trading.connectors.alpaca.profiles import ALPACA_PROFILES
from codex_trading.trading.connectors.binance.profiles import BINANCE_PROFILES
from codex_trading.trading.connectors.dhan.profiles import DHAN_PROFILES
from codex_trading.trading.connectors.futu.profiles import FUTU_PROFILES
from codex_trading.trading.connectors.ibkr.profiles import IBKR_PROFILES
from codex_trading.trading.connectors.longbridge.profiles import LONGBRIDGE_PROFILES
from codex_trading.trading.connectors.okx.profiles import OKX_PROFILES
from codex_trading.trading.connectors.robinhood.profiles import ROBINHOOD_PROFILES
from codex_trading.trading.connectors.shoonya.profiles import SHOONYA_PROFILES
from codex_trading.trading.connectors.tiger.profiles import TIGER_PROFILES
from codex_trading.trading.connectors.trading212.profiles import TRADING212_PROFILES
from codex_trading.trading.runtime import get_runtime_root
from codex_trading.trading.types import READ_CAPABILITIES, TradingProfile

CONFIG_FILENAME = "trading-connections.json"
DEFAULT_PROFILE_ID = "ibkr-paper-local"

_SOURCE_PROFILES: tuple[TradingProfile, ...] = (
    *IBKR_PROFILES,
    *ROBINHOOD_PROFILES,
    *TIGER_PROFILES,
    *LONGBRIDGE_PROFILES,
    *ALPACA_PROFILES,
    *OKX_PROFILES,
    *BINANCE_PROFILES,
    *FUTU_PROFILES,
    *DHAN_PROFILES,
    *SHOONYA_PROFILES,
    *TRADING212_PROFILES,
)


def _readonly_profile(profile: TradingProfile) -> TradingProfile:
    """Project a baseline profile onto the first-release read-only boundary."""
    capabilities = tuple(cap for cap in profile.capabilities if cap in READ_CAPABILITIES)
    return TradingProfile(
        id=profile.id,
        connector=profile.connector,
        label=profile.label,
        environment=profile.environment,
        transport=profile.transport,
        capabilities=capabilities,
        readonly=True,
        config={**profile.config, "readonly": True},
        notes=f"{profile.notes} Codex-Trading first release is read-only.".strip(),
    )


BUILTIN_PROFILES: tuple[TradingProfile, ...] = tuple(
    _readonly_profile(profile) for profile in _SOURCE_PROFILES
)


def config_path() -> Path:
    """Return the trading connector config path."""
    return get_runtime_root() / CONFIG_FILENAME


def list_profiles() -> list[TradingProfile]:
    """Return built-in trading connector profiles."""
    return list(BUILTIN_PROFILES)


def profile_by_id(profile_id: str | None = None) -> TradingProfile:
    """Resolve a profile id or the saved selected profile.

    Args:
        profile_id: Optional explicit profile id.

    Returns:
        Matching profile.

    Raises:
        ValueError: If the profile id is unknown.
    """
    target = (profile_id or load_selected_profile_id()).strip().lower()
    for profile in BUILTIN_PROFILES:
        if profile.id == target:
            return profile
    raise ValueError(f"unknown trading connector profile: {target}")


def load_selected_profile_id() -> str:
    """Load the selected trading profile id."""
    path = config_path()
    if not path.exists():
        return DEFAULT_PROFILE_ID
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return DEFAULT_PROFILE_ID
    selected = str(payload.get("selected_profile") or DEFAULT_PROFILE_ID).strip().lower()
    return selected or DEFAULT_PROFILE_ID


def save_selected_profile_id(profile_id: str) -> Path:
    """Persist the selected trading profile id."""
    profile = profile_by_id(profile_id)
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"selected_profile": profile.id}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return path
