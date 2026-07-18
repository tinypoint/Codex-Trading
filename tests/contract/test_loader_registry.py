from __future__ import annotations

import pytest

from codex_trading.market_data.loaders.base import NoAvailableSourceError
from codex_trading.market_data.loaders.registry import (
    FALLBACK_CHAINS,
    LOADER_REGISTRY,
    get_loader_cls_with_fallback,
    register,
    resolve_loader,
)


@pytest.fixture(autouse=True)
def restore_registry():
    original = dict(LOADER_REGISTRY)
    yield
    LOADER_REGISTRY.clear()
    LOADER_REGISTRY.update(original)


def _loader(name: str, markets: set[str], available: bool):
    class FakeLoader:
        def is_available(self) -> bool:
            return available

    FakeLoader.name = name
    FakeLoader.markets = markets
    FakeLoader.requires_auth = False
    return FakeLoader


def test_explicit_local_fails_closed_without_network_fallback() -> None:
    register(_loader("local", {"us_equity"}, False))
    with pytest.raises(NoAvailableSourceError, match="does not fall back"):
        get_loader_cls_with_fallback("local")


def test_market_fallback_uses_first_available_registered_loader(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(FALLBACK_CHAINS, "test_market", ["first", "second"])
    register(_loader("first", {"test_market"}, False))
    second = register(_loader("second", {"test_market"}, True))

    assert isinstance(resolve_loader("test_market"), second)


def test_unknown_source_is_explicit() -> None:
    with pytest.raises(NoAvailableSourceError, match="Unknown data source"):
        get_loader_cls_with_fallback("not-a-source")
