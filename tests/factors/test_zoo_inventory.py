from pathlib import Path

from codex_trading.factors.registry import Registry


def test_bundled_zoo_counts_and_metadata_are_complete():
    registry = Registry()

    assert registry.health() == {"loaded": 461, "failed": 0, "errors": []}
    assert {
        zoo: len(registry.list(zoo=zoo))
        for zoo in (
            "alpha101",
            "gtja191",
            "qlib158",
            "academic",
            "fundamental",
        )
    } == {
        "alpha101": 101,
        "gtja191": 191,
        "qlib158": 154,
        "academic": 11,
        "fundamental": 4,
    }
    for alpha_id in registry.list():
        metadata = registry.get(alpha_id).meta
        assert metadata["formula_latex"]
        assert metadata["columns_required"]
        assert metadata["universe"]


def test_required_zoo_licenses_are_packaged():
    zoo = Path(__file__).parents[2] / "src" / "codex_trading" / "factors" / "zoo"

    assert all(
        (zoo / name / "LICENSE.md").is_file()
        for name in ("academic", "alpha101", "gtja191", "qlib158")
    )
    assert (zoo / "qlib158" / "NOTICE").is_file()
