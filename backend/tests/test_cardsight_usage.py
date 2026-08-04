"""CardSight usage dashboard and query-normalization tests."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.card_set import CardSet
from app.models.catalog import CatalogCard, CatalogSet
from app.models.card import Sport
from app.services import api_usage, provider_cache
from app.services.cardsight_usage import activity_label_for_event, usage_status


API_KEY = "test-cardsight-key-usage-dashboard-012345"


def _http_response(status_code: int, payload: Any = None) -> httpx.Response:
    request = httpx.Request("GET", "https://api.cardsight.ai/v1/catalog/cards")
    if payload is None:
        return httpx.Response(status_code, request=request)
    return httpx.Response(status_code, json=payload, request=request)


def _patch_httpx(handler):
    client = MagicMock()
    client.request.side_effect = handler
    cm = MagicMock()
    cm.__enter__.return_value = client
    cm.__exit__.return_value = False
    return patch("app.integrations.cardsight.client.httpx.Client", return_value=cm), client


@pytest.fixture()
def cardsight_configured(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CARDSIGHT_API_KEY", API_KEY)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_usage_status_thresholds() -> None:
    assert usage_status(200) == "normal"
    assert usage_status(100) == "low"
    assert usage_status(25) == "critical"
    assert usage_status(0) == "exhausted"


def test_activity_label_for_event() -> None:
    assert activity_label_for_event(
        operation="set_search",
        cache_hit=True,
        counted_against_budget=False,
    ) == ("✓ Local search (0 API calls)", 0)
    assert activity_label_for_event(
        operation="set_search",
        cache_hit=False,
        counted_against_budget=True,
    ) == ("Search CardSight (1 API call)", 1)
    assert activity_label_for_event(
        operation="release_detail",
        cache_hit=False,
        counted_against_budget=True,
    ) == ("Refresh metadata (1 API call)", 1)
    assert activity_label_for_event(
        operation="checklist_import",
        cache_hit=False,
        counted_against_budget=False,
    ) == ("Import checklist (0 API calls)", 0)
    assert activity_label_for_event(
        operation="checklist_browse",
        cache_hit=False,
        counted_against_budget=False,
    ) == ("Browse checklist (0 API calls)", 0)


def test_usage_endpoint_reports_budget_and_hides_secrets(
    client: TestClient, db_session: Session, cardsight_configured: None
) -> None:
    api_usage.record_usage(
        db_session,
        provider="cardsight",
        operation="set_search",
        success=True,
        counted_against_budget=True,
        cache_hit=False,
    )
    api_usage.record_usage(
        db_session,
        provider="cardsight",
        operation="release_card_search",
        success=True,
        counted_against_budget=False,
        cache_hit=True,
    )

    response = client.get("/api/integrations/cardsight/usage")
    assert response.status_code == 200
    body = response.json()
    assert body["monthly_budget"] >= 1
    assert body["calls_used"] == 1
    assert body["calls_remaining"] == body["monthly_budget"] - 1
    assert body["cache_hits"] == 1
    assert body["outbound_calls"]["set_search"] == 1
    assert body["breakdown"]["external_searches"] == 1
    assert body["breakdown"]["cache_hits"] == 1
    assert body["breakdown"]["checklist_imports"] == 0
    assert body["recent_calls"][0]["activity_label"]
    assert "api_calls" in body["recent_calls"][0]
    assert body["status"] in {"normal", "low", "critical", "exhausted"}
    assert "api_key" not in body
    assert "CARDSIGHT_API_KEY" not in str(body)
    assert API_KEY not in str(body)


def test_normalize_query_equivalents() -> None:
    assert provider_cache.normalize_query("Patrick Williams") == provider_cache.normalize_query(
        "  patrick   williams  "
    )
    assert provider_cache.normalize_card_number("#148") == provider_cache.normalize_card_number(
        "148"
    )


def test_release_card_cache_survives_across_lookups(
    client: TestClient, cardsight_configured: None
) -> None:
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    created = client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent["id"],
            "provider": "cardsight",
            "provider_release_id": "rel-cache-1",
            "display_name": "Cache Set",
            "year": "2025-26",
            "manufacturer": "Topps",
            "sport": "Basketball",
            "brand": "Hoops",
            "expected_card_count": 10,
        },
    ).json()
    card_set_id = created["card_set"]["id"]

    def handler(method, url, **kwargs):
        return _http_response(
            200,
            {
                "cards": [
                    {
                        "id": "c1",
                        "name": "Patrick Williams",
                        "number": "12",
                        "setName": "Base Set",
                        "releaseName": "Cache Set",
                        "releaseYear": "2025-26",
                        "releaseId": "rel-cache-1",
                    }
                ]
            },
        )

    patcher, mock_client = _patch_httpx(handler)
    with patcher:
        first = client.get(
            f"/api/card-sets/{card_set_id}/cards/search?player=Patrick%20Williams"
        )
        second = client.get(
            f"/api/card-sets/{card_set_id}/cards/search?player=%20patrick%20%20williams%20"
        )
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["external_call_made"] is True
    assert second.json()["external_call_made"] is False
    assert second.json()["cached"] is True
    assert mock_client.request.call_count == 1


def test_imported_checklist_bypasses_cardsight(
    client: TestClient, db_session: Session, cardsight_configured: None
) -> None:
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    created = client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent["id"],
            "provider": "cardsight",
            "provider_release_id": "rel-local-1",
            "display_name": "Local Checklist Set",
            "year": "2025-26",
            "manufacturer": "Topps",
            "sport": "Basketball",
            "brand": "Hoops",
            "expected_card_count": 10,
        },
    ).json()
    card_set_id = created["card_set"]["id"]

    catalog_set = CatalogSet(
        sport=Sport.BASKETBALL,
        season="2025-26",
        year=2025,
        manufacturer="Topps",
        product_name="Local Checklist Set",
        release_name="Local Checklist Set",
        source_name="test",
    )
    db_session.add(catalog_set)
    db_session.flush()
    db_session.add(
        CatalogCard(
            catalog_set_id=catalog_set.id,
            sport=Sport.BASKETBALL,
            season="2025-26",
            manufacturer="Topps",
            product_name="Local Checklist Set",
            card_number="148",
            player_name="Mitchell Robinson",
            team="NYK",
            subset="Base Set",
            parallel="",
            variation="",
            source_record_id="local-148",
        )
    )
    card_set = db_session.get(CardSet, card_set_id)
    assert card_set is not None
    card_set.catalog_set_id = catalog_set.id
    card_set.checklist_card_count = 1
    db_session.commit()

    patcher, mock_client = _patch_httpx(lambda *_a, **_k: _http_response(500))
    with patcher:
        response = client.get(
            f"/api/card-sets/{card_set_id}/cards/search?player=Mitchell"
        )
    assert response.status_code == 200
    body = response.json()
    assert body["external_call_made"] is False
    assert body["provider"] == "local"
    assert body["count"] == 1
    assert body["results"][0]["card_number"] == "148"
    assert mock_client.request.call_count == 0
