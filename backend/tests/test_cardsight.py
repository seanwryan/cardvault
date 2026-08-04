"""CardSight integration tests — all HTTP responses are mocked (never live)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Generator, Optional
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services import api_usage

API_KEY = "test-cardsight-key-do-not-leak-012345"


SAMPLE_CARD = {
    "id": "cs-iverson-1996-171",
    "name": "Allen Iverson",
    "year": 1996,
    "manufacturer": "Topps",
    "set_name": "Topps",
    "card_number": "171",
    "sport": "basketball",
    "team": "Philadelphia 76ers",
    "rookie_card": True,
}


def _http_response(
    status_code: int,
    payload: Any = None,
    *,
    text: Optional[str] = None,
) -> httpx.Response:
    request = httpx.Request("GET", "https://api.cardsight.ai/v1/test")
    if text is not None:
        return httpx.Response(status_code, text=text, request=request)
    if payload is None:
        return httpx.Response(status_code, request=request)
    return httpx.Response(status_code, json=payload, request=request)


@pytest.fixture()
def cardsight_configured(monkeypatch: pytest.MonkeyPatch) -> Generator[None, None, None]:
    monkeypatch.setenv("CARDSIGHT_API_KEY", API_KEY)
    monkeypatch.setenv("CARDSIGHT_BASE_URL", "https://api.cardsight.ai")
    monkeypatch.setenv("CARDSIGHT_MONTHLY_CALL_BUDGET", "650")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def cardsight_unconfigured(monkeypatch: pytest.MonkeyPatch) -> Generator[None, None, None]:
    monkeypatch.delenv("CARDSIGHT_API_KEY", raising=False)
    monkeypatch.setenv("CARDSIGHT_API_KEY", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _patch_httpx(handler: Callable[[str, str], httpx.Response]):
    """Patch httpx.Client so CardSight never leaves the process."""

    def request(method: str, url: str, **_kwargs: Any) -> httpx.Response:
        return handler(method, url)

    client = MagicMock()
    client.request.side_effect = request
    cm = MagicMock()
    cm.__enter__.return_value = client
    cm.__exit__.return_value = False
    return patch("app.integrations.cardsight.client.httpx.Client", return_value=cm), client


def test_app_starts_without_api_key(
    client: TestClient,
    cardsight_unconfigured: None,
) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_cardsight_status_unconfigured(
    client: TestClient,
    cardsight_unconfigured: None,
) -> None:
    response = client.get("/api/integrations/cardsight/status")
    assert response.status_code == 200
    data = response.json()
    assert data["configured"] is False
    assert data["available"] is False
    assert data["provider"] == "cardsight"
    assert data["local_monthly_budget"] == 650
    assert data["local_calls_used"] == 0
    assert data["local_calls_remaining"] == 650
    assert API_KEY not in json.dumps(data)


def test_api_key_never_present_in_status_or_search(
    client: TestClient,
    cardsight_configured: None,
) -> None:
    def handler(_method: str, url: str) -> httpx.Response:
        if "catalog/search" in url:
            return _http_response(200, [SAMPLE_CARD])
        return _http_response(404, {"error": "missing"})

    patched, _ = _patch_httpx(handler)
    with patched:
        status = client.get("/api/integrations/cardsight/status")
        search = client.get("/api/catalog/search", params={"q": "Iverson", "provider": "cardsight"})
    blob = json.dumps(status.json()) + json.dumps(search.json())
    assert API_KEY not in blob
    assert "X-API-Key" not in blob


def test_catalog_search_normalization_top_level_list(
    client: TestClient,
    cardsight_configured: None,
) -> None:
    patched, mock_client = _patch_httpx(
        lambda _m, _u: _http_response(200, [SAMPLE_CARD])
    )
    with patched:
        response = client.get(
            "/api/catalog/search",
            params={"q": "Iverson", "provider": "cardsight"},
        )
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    card = data["results"][0]
    assert card["provider"] == "cardsight"
    assert card["provider_card_id"] == "cs-iverson-1996-171"
    assert card["player_name"] == "Allen Iverson"
    assert card["year"] == 1996
    assert card["card_number"] == "171"
    assert mock_client.request.call_count == 1


@pytest.mark.parametrize(
    "wrapper_key",
    ["data", "results", "items", "cards"],
)
def test_catalog_search_wrapper_shapes(
    client: TestClient,
    cardsight_configured: None,
    wrapper_key: str,
) -> None:
    patched, _ = _patch_httpx(
        lambda _m, _u: _http_response(200, {wrapper_key: [SAMPLE_CARD]})
    )
    with patched:
        response = client.get(
            "/api/catalog/search",
            params={"q": "Iverson", "provider": "cardsight"},
        )
    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["results"][0]["provider"] == "cardsight"


def test_malformed_search_response_returns_empty(
    client: TestClient,
    cardsight_configured: None,
) -> None:
    patched, _ = _patch_httpx(lambda _m, _u: _http_response(200, {"weird": True}))
    with patched:
        response = client.get(
            "/api/catalog/search",
            params={"q": "Iverson", "provider": "cardsight"},
        )
    assert response.status_code == 200
    assert response.json()["count"] == 0


def test_card_detail_lookup(
    client: TestClient,
    cardsight_configured: None,
) -> None:
    patched, _ = _patch_httpx(lambda _m, _u: _http_response(200, SAMPLE_CARD))
    with patched:
        response = client.get("/api/catalog/cards/cardsight/cs-iverson-1996-171")
    assert response.status_code == 200
    assert response.json()["player_name"] == "Allen Iverson"
    assert response.json()["provider"] == "cardsight"


def test_direct_pricing_summary(
    client: TestClient,
    cardsight_configured: None,
) -> None:
    payload = {
        "estimated_value": 125.5,
        "currency": "USD",
        "low": 100,
        "high": 150,
        "sample_size": 12,
    }
    patched, _ = _patch_httpx(lambda _m, _u: _http_response(200, payload))
    with patched:
        response = client.get(
            "/api/catalog/cards/cardsight/cs-iverson-1996-171/valuation"
        )
    assert response.status_code == 200
    data = response.json()
    assert data["estimated_value"] == "125.5"
    assert data["source"] == "cardsight"
    assert data["valuation_type"] == "provider_summary"
    assert data["confidence"] == "high"


def test_pricing_median_from_raw_sales(
    client: TestClient,
    cardsight_configured: None,
) -> None:
    payload = {
        "sales": [
            {"price": 40, "type": "raw"},
            {"price": 60, "type": "ungraded"},
            {"price": 50, "type": "raw"},
            {"price": 900, "type": "psa_10"},
        ]
    }
    patched, _ = _patch_httpx(lambda _m, _u: _http_response(200, payload))
    with patched:
        response = client.get(
            "/api/catalog/cards/cardsight/cs-iverson-1996-171/valuation"
        )
    assert response.status_code == 200
    data = response.json()
    assert data["estimated_value"] == "50.00"
    assert data["valuation_type"] == "derived_median_estimate"
    assert data["sample_size"] == 3
    assert data["raw_count"] == 3


def test_pricing_no_valid_comparable_sales(
    client: TestClient,
    cardsight_configured: None,
) -> None:
    payload = {
        "sales": [
            {"price": 0, "type": "raw"},
            {"price": -5, "type": "raw"},
            {"price": None, "type": "raw"},
            {"price": 10, "type": "raw"},
        ]
    }
    patched, _ = _patch_httpx(lambda _m, _u: _http_response(200, payload))
    with patched:
        response = client.get(
            "/api/catalog/cards/cardsight/cs-iverson-1996-171/valuation"
        )
    assert response.status_code == 200
    data = response.json()
    assert data["estimated_value"] is None
    assert data["valuation_type"] == "unavailable"
    assert data["message"] == "valuation_unavailable"


def test_search_caching_prevents_second_call(
    client: TestClient,
    cardsight_configured: None,
    db_session: Session,
) -> None:
    patched, mock_client = _patch_httpx(
        lambda _m, _u: _http_response(200, [SAMPLE_CARD])
    )
    with patched:
        first = client.get(
            "/api/catalog/search",
            params={"q": "  Allen   Iverson ", "provider": "cardsight", "limit": 10},
        )
        second = client.get(
            "/api/catalog/search",
            params={"q": "allen iverson", "provider": "cardsight", "limit": 10},
        )
    assert first.status_code == 200
    assert second.status_code == 200
    assert mock_client.request.call_count == 1
    assert api_usage.count_budget_usage(db_session) == 1


def test_card_detail_caching_prevents_second_call(
    client: TestClient,
    cardsight_configured: None,
) -> None:
    patched, mock_client = _patch_httpx(lambda _m, _u: _http_response(200, SAMPLE_CARD))
    with patched:
        assert client.get("/api/catalog/cards/cardsight/cs-iverson-1996-171").status_code == 200
        assert client.get("/api/catalog/cards/cardsight/cs-iverson-1996-171").status_code == 200
    assert mock_client.request.call_count == 1


def test_pricing_cooldown_prevents_second_call(
    client: TestClient,
    cardsight_configured: None,
) -> None:
    patched, mock_client = _patch_httpx(
        lambda _m, _u: _http_response(200, {"estimated_value": 99, "currency": "USD"})
    )
    with patched:
        first = client.get("/api/catalog/cards/cardsight/cs-iverson-1996-171/valuation")
        second = client.get("/api/catalog/cards/cardsight/cs-iverson-1996-171/valuation")
    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["cache_hit"] is True
    assert mock_client.request.call_count == 1


def test_cache_hits_do_not_consume_budget(
    client: TestClient,
    cardsight_configured: None,
    db_session: Session,
) -> None:
    patched, _ = _patch_httpx(lambda _m, _u: _http_response(200, [SAMPLE_CARD]))
    with patched:
        client.get("/api/catalog/search", params={"q": "Iverson", "provider": "cardsight"})
        client.get("/api/catalog/search", params={"q": "Iverson", "provider": "cardsight"})
    assert api_usage.count_budget_usage(db_session) == 1


def test_real_calls_consume_budget(
    client: TestClient,
    cardsight_configured: None,
    db_session: Session,
) -> None:
    call_n = {"n": 0}

    def handler(_m: str, url: str) -> httpx.Response:
        call_n["n"] += 1
        if "search" in url:
            return _http_response(200, [{"id": f"c{call_n['n']}", "name": f"Player {call_n['n']}", "year": 2020}])
        return _http_response(404)

    patched, _ = _patch_httpx(handler)
    with patched:
        client.get("/api/catalog/search", params={"q": "one", "provider": "cardsight"})
        client.get("/api/catalog/search", params={"q": "two", "provider": "cardsight"})
    assert api_usage.count_budget_usage(db_session) == 2


def test_local_budget_blocks_at_limit(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    db_session: Session,
) -> None:
    monkeypatch.setenv("CARDSIGHT_API_KEY", API_KEY)
    monkeypatch.setenv("CARDSIGHT_MONTHLY_CALL_BUDGET", "1")
    get_settings.cache_clear()

    patched, mock_client = _patch_httpx(
        lambda _m, _u: _http_response(200, [SAMPLE_CARD])
    )
    with patched:
        first = client.get(
            "/api/catalog/search",
            params={"q": "Iverson", "provider": "cardsight"},
        )
        second = client.get(
            "/api/catalog/search",
            params={"q": "Different query", "provider": "cardsight"},
        )
    assert first.status_code == 200
    assert first.json()["count"] == 1
    assert second.status_code == 200
    assert second.json()["count"] == 0
    assert mock_client.request.call_count == 1
    assert api_usage.count_budget_usage(db_session) == 1

    status = client.get("/api/integrations/cardsight/status").json()
    assert status["local_calls_remaining"] == 0
    assert status["last_error"] == "cardsight_monthly_budget_reached"
    get_settings.cache_clear()


@pytest.mark.parametrize("status_code", [401, 403])
def test_authentication_errors(
    client: TestClient,
    cardsight_configured: None,
    status_code: int,
) -> None:
    patched, _ = _patch_httpx(lambda _m, _u: _http_response(status_code, {"error": "nope"}))
    with patched:
        response = client.get(
            "/api/catalog/cards/cardsight/cs-iverson-1996-171/valuation"
        )
    assert response.status_code == 502
    assert response.json()["detail"]["code"] == "cardsight_authentication_failed"


def test_rate_limit_handling(
    client: TestClient,
    cardsight_configured: None,
) -> None:
    patched, _ = _patch_httpx(lambda _m, _u: _http_response(429, text="rate limit"))
    with patched:
        response = client.get(
            "/api/catalog/cards/cardsight/cs-iverson-1996-171/valuation"
        )
    assert response.status_code == 429
    assert response.json()["detail"]["code"] == "cardsight_rate_limited"


def test_timeout_and_5xx_handling(
    client: TestClient,
    cardsight_configured: None,
) -> None:
    patched, mock_client = _patch_httpx(lambda _m, _u: _http_response(503, {"error": "down"}))
    with patched:
        response = client.get(
            "/api/catalog/cards/cardsight/cs-iverson-1996-171/valuation"
        )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "cardsight_unavailable"

    def boom(*_a: Any, **_k: Any) -> httpx.Response:
        raise httpx.TimeoutException("slow")

    mock_client.request.side_effect = boom
    with patched:
        timeout = client.get(
            "/api/catalog/cards/cardsight/cs-iverson-1996-171/valuation"
        )
    assert timeout.status_code == 503
    assert timeout.json()["detail"]["code"] == "cardsight_unavailable"


def test_auto_provider_falls_back_to_local_and_mock(
    client: TestClient,
    cardsight_configured: None,
) -> None:
    patched, _ = _patch_httpx(lambda _m, _u: _http_response(503, {"error": "down"}))
    with patched:
        response = client.get(
            "/api/catalog/search",
            params={"q": "1996 Topps Allen Iverson 171", "provider": "auto"},
        )
    assert response.status_code == 200
    data = response.json()
    assert data["count"] >= 1
    assert data["fallback_used"] is True
    assert data["results"][0]["provider"] == "mock"


def test_mock_provider_remains_available(client: TestClient) -> None:
    response = client.get(
        "/api/catalog/search",
        params={"q": "Allen Iverson", "provider": "mock"},
    )
    assert response.status_code == 200
    assert response.json()["count"] >= 1
    assert response.json()["results"][0]["provider"] == "mock"


def test_manual_valuation_not_overwritten(
    client: TestClient,
    cardsight_configured: None,
    sample_card_payload: dict[str, Any],
) -> None:
    created = client.post(
        "/api/cards",
        json={
            **sample_card_payload,
            "catalog_provider": "cardsight",
            "catalog_card_id": "cs-iverson-1996-171",
            "estimated_value": "999.00",
            "valuation_source": "manual",
            "valuation_is_manual": True,
        },
    ).json()

    patched, _ = _patch_httpx(
        lambda _m, _u: _http_response(200, {"estimated_value": 50, "currency": "USD"})
    )
    with patched:
        refresh = client.post(f"/api/cards/{created['id']}/valuation/refresh")
    assert refresh.status_code == 200
    body = refresh.json()
    assert body["manual_value_preserved"] is True
    assert body["applied_to_card"] is False

    card = client.get(f"/api/cards/{created['id']}").json()
    assert card["estimated_value"] == "999.00"
    assert card["valuation_is_manual"] is True


def test_existing_cards_remain_intact(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    created = client.post("/api/cards", json=sample_card_payload).json()
    card_id = created["id"]
    # Exercise CardSight tables via status without wiping inventory.
    status = client.get("/api/integrations/cardsight/status")
    assert status.status_code == 200
    fetched = client.get(f"/api/cards/{card_id}")
    assert fetched.status_code == 200
    assert fetched.json()["player_name"] == sample_card_payload["player_name"]


def test_migration_upgrade_and_downgrade(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Alembic 004 upgrades and downgrades cleanly on a throwaway SQLite DB."""
    from alembic import command
    from alembic.config import Config

    db_path = tmp_path / "migrate.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    get_settings.cache_clear()
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(cfg, "003_local_catalog")
    command.upgrade(cfg, "004_cardsight_infra")
    command.downgrade(cfg, "003_local_catalog")
    command.upgrade(cfg, "004_cardsight_infra")
    get_settings.cache_clear()
