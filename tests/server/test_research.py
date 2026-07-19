from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from codex_trading.server.api import research as research_api
from codex_trading.server.app import create_app
from codex_trading.server.correlation import (
    CorrelationError,
    CorrelationProviderError,
    compute_correlation,
)
from codex_trading.server.settings import ServerSettings


def _fixture_fetcher(*, codes: list[str], **_kwargs: object) -> dict[str, object]:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    payload: dict[str, object] = {}
    closes = {
        "AAA.US": [10, 11, 12, 11, 13, 14],
        "BBB.US": [20, 19, 21, 22, 23, 24],
        "CCC.US": [30, 31, 29, 32, 34, 33],
    }
    for code in codes:
        payload[code] = [
            {"date": (start + timedelta(days=index)).date().isoformat(), "close": close}
            for index, close in enumerate(closes[code])
        ]
    return payload


def _client(tmp_path) -> TestClient:
    home = tmp_path / ".codex"
    home.mkdir()
    settings = ServerSettings(
        repository_root=tmp_path,
        codex_home=home,
        frontend_dist=tmp_path / "frontend" / "dist",
    )
    return TestClient(
        create_app(settings=settings, codex=SimpleNamespace()),
        client=("127.0.0.1", 50000),
    )


@pytest.mark.parametrize("method", ["pearson", "spearman"])
def test_correlation_uses_aligned_finite_offline_fixture(method: str) -> None:
    result = compute_correlation(
        ["AAA.US", "BBB.US", "CCC.US"],
        30,
        method,
        fetcher=_fixture_fetcher,
        now=datetime(2026, 2, 1, tzinfo=UTC),
    )
    assert result["labels"] == ["AAA.US", "BBB.US", "CCC.US"]
    assert len(result["matrix"]) == 3
    assert all(row[index] == 1.0 for index, row in enumerate(result["matrix"]))


def test_correlation_reports_provider_and_sample_failures() -> None:
    with pytest.raises(CorrelationProviderError, match="BBB.US"):
        compute_correlation(
            ["AAA.US", "BBB.US"],
            30,
            "pearson",
            fetcher=lambda **_kwargs: {"AAA.US": [], "_unresolved": ["BBB.US"]},
        )
    with pytest.raises(CorrelationError, match="fewer than 4"):
        compute_correlation(
            ["AAA.US", "BBB.US"],
            30,
            "pearson",
            fetcher=lambda **_kwargs: {
                "AAA.US": [{"date": "2026-01-01", "close": 1}],
                "BBB.US": [{"date": "2026-01-01", "close": 2}],
            },
        )


def test_correlation_api_contract_and_validation(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fixture_compute(codes: list[str], days: int, method: str) -> dict[str, object]:
        return compute_correlation(codes, days, method, fetcher=_fixture_fetcher)

    monkeypatch.setattr(research_api, "compute_correlation", fixture_compute)
    with _client(tmp_path) as client:
        response = client.get(
            "/correlation",
            params={"codes": "AAA.US,BBB.US", "days": 30, "method": "spearman"},
        )
        assert response.status_code == 200
        assert response.json()["labels"] == ["AAA.US", "BBB.US"]
        assert (
            client.get(
                "/correlation", params={"codes": "AAA.US", "days": 30, "method": "pearson"}
            ).status_code
            == 422
        )
        assert (
            client.get(
                "/correlation",
                params={"codes": "AAA.US,BBB.US", "days": 30, "method": "kendall"},
            ).status_code
            == 422
        )
