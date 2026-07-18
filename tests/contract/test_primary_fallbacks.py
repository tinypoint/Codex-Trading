import pytest

from codex_trading.market_data.loaders.registry import resolve_loader


@pytest.mark.parametrize(
    "market,expected",
    [("a_share", "tencent"), ("us_equity", "yahoo"), ("hk_equity", "yahoo"), ("crypto", "okx")],
)
def test_primary_market_chain_resolves_installed_public_loader(market, expected):
    assert resolve_loader(market).name == expected
