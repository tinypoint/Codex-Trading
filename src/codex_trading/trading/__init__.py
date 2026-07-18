"""Read-only trading connector profiles and query service."""

from codex_trading.trading.profiles import (
    list_profiles,
    load_selected_profile_id,
    profile_by_id,
    save_selected_profile_id,
)
from codex_trading.trading.service import (
    check_connection,
    get_account,
    get_history,
    get_open_orders,
    get_positions,
    get_quote,
)

__all__ = [
    "check_connection",
    "get_account",
    "get_history",
    "get_open_orders",
    "get_positions",
    "get_quote",
    "list_profiles",
    "load_selected_profile_id",
    "profile_by_id",
    "save_selected_profile_id",
]
