"""CardSet enrichment and release-card search tests."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.card_set import CardSet
from app.services.card_set_enrichment import (
    apply_normalized_to_card_set,
    normalize_release_detail,
)


API_KEY = "test-cardsight-key-enrich-0123456789"


def _http_response(status_code: int, payload: Any = None) -> httpx.Response:
    request = httpx.Request("GET", "https://api.cardsight.ai/v1/catalog/releases/x")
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


def _create_shallow_hoops(client: TestClient) -> dict:
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    response = client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent["id"],
            "provider": "cardsight",
            "provider_release_id": "rel-hoops-enrich",
            "display_name": "NBA Hoops",
            "year": "2025-26",
            "release_name": "NBA Hoops",
        },
    )
    assert response.status_code == 201
    return response.json()


def test_normalize_release_detail_fills_manufacturer_from_id_list() -> None:
    release = {
        "id": "rel-1",
        "name": "NBA Hoops",
        "year": "2025-26",
        "manufacturerId": "mfr-topps",
        "segmentId": "seg-bball",
        "sets": [
            {"name": "Base Set", "cardCount": 300},
            {"name": "Insert", "cardCount": 50},
        ],
    }
    manufacturers = {"manufacturers": [{"id": "mfr-topps", "name": "Topps"}]}
    segments = {"segments": [{"id": "seg-bball", "name": "Basketball"}]}
    normalized = normalize_release_detail(
        release,
        manufacturers_payload=manufacturers,
        segments_payload=segments,
    )
    assert normalized["year"] == "2025-26"
    assert normalized["manufacturer"] == "Topps"
    assert normalized["sport"] == "Basketball"
    assert normalized["canonical_name"] == "NBA Hoops"
    assert normalized["expected_card_count"] == 350


def test_apply_normalized_preserves_nonblank_local_values(db_session: Session) -> None:
    card_set = CardSet(
        provider="cardsight",
        provider_release_id="rel-preserve",
        canonical_name="Local Name",
        display_name="Local Name",
        year="2025-26",
        manufacturer="Panini",
    )
    db_session.add(card_set)
    db_session.flush()

    changed = apply_normalized_to_card_set(
        card_set,
        {
            "year": "2025",
            "manufacturer": "Topps",
            "brand": "NBA Hoops",
            "sport": "Basketball",
            "canonical_name": "NBA Hoops",
            "expected_card_count": 300,
        },
    )
    assert card_set.year == "2025-26"
    assert card_set.manufacturer == "Panini"
    assert card_set.brand == "NBA Hoops"
    assert card_set.sport == "Basketball"
    assert "brand" in changed
    assert "year" not in changed
    assert "manufacturer" not in changed


def test_enrich_endpoint_fills_missing_manufacturer(
    client: TestClient, cardsight_configured: None
) -> None:
    created = _create_shallow_hoops(client)
    card_set_id = created["card_set"]["id"]
    assert created["card_set"]["manufacturer"] is None

    def handler(method, url, **kwargs):
        path = str(url)
        if path.endswith("/v1/catalog/releases/rel-hoops-enrich"):
            return _http_response(
                200,
                {
                    "id": "rel-hoops-enrich",
                    "name": "NBA Hoops",
                    "year": "2025-26",
                    "manufacturerId": "mfr-1",
                    "segmentId": "seg-1",
                    "sets": [{"name": "Base Set", "cardCount": 300}],
                },
            )
        if "/v1/catalog/manufacturers" in path:
            return _http_response(
                200, {"manufacturers": [{"id": "mfr-1", "name": "Topps"}]}
            )
        if "/v1/catalog/segments" in path:
            return _http_response(
                200, {"segments": [{"id": "seg-1", "name": "Basketball"}]}
            )
        return _http_response(404, {"error": "unexpected", "path": path})

    patcher, mock_client = _patch_httpx(handler)
    with patcher:
        first = client.post(f"/api/card-sets/{card_set_id}/enrich?force=true")
        assert first.status_code == 200, first.text
        body = first.json()
        assert body["external_call_made"] is True
        assert body["after"]["manufacturer"] == "Topps"
        assert body["after"]["year"] == "2025-26"
        assert body["after"]["sport"] == "Basketball"
        assert body["normalized"]["manufacturer"] == "Topps"

        second = client.post(f"/api/card-sets/{card_set_id}/enrich?force=true")
        assert second.status_code == 200
        assert second.json()["external_call_made"] is False
        assert mock_client.request.call_count >= 1


def test_manual_edit_set_details(client: TestClient) -> None:
    created = _create_shallow_hoops(client)
    card_set_id = created["card_set"]["id"]
    response = client.patch(
        f"/api/card-sets/{card_set_id}",
        json={"manufacturer": "Topps", "sport": "Basketball", "league": "NBA"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["manufacturer"] == "Topps"
    assert data["sport"] == "Basketball"
    assert data["year"] == "2025-26"


def test_release_card_search_returns_card_number(
    client: TestClient, cardsight_configured: None
) -> None:
    created = _create_shallow_hoops(client)
    card_set_id = created["card_set"]["id"]

    def handler(method, url, **kwargs):
        params = kwargs.get("params") or {}
        assert params.get("releaseId") == "rel-hoops-enrich"
        assert params.get("name") == "Mitchell Robinson"
        return _http_response(
            200,
            {
                "cards": [
                    {
                        "id": "card-148",
                        "name": "Mitchell Robinson",
                        "number": "148",
                        "setName": "Base Set",
                        "releaseName": "NBA Hoops",
                        "releaseYear": "2025-26",
                        "releaseId": "rel-hoops-enrich",
                        "attributes": ["NBA-NYK"],
                    }
                ],
                "total_count": 1,
            },
        )

    patcher, mock_client = _patch_httpx(handler)
    with patcher:
        first = client.get(
            f"/api/card-sets/{card_set_id}/cards/search"
            "?player=Mitchell%20Robinson&limit=5"
        )
        assert first.status_code == 200, first.text
        body = first.json()
        assert body["external_call_made"] is True
        assert body["count"] == 1
        card = body["results"][0]
        assert card["player_name"] == "Mitchell Robinson"
        assert card["card_number"] == "148"
        assert card["card_number_available"] is True
        assert card["match_source"] == "release"
        assert card["provider_release_id"] == "rel-hoops-enrich"
        assert card["year_label"] == "2025-26"

        second = client.get(
            f"/api/card-sets/{card_set_id}/cards/search"
            "?player=Mitchell%20Robinson&limit=5"
        )
        assert second.status_code == 200
        assert second.json()["external_call_made"] is False
        assert second.json()["cached"] is True
        assert mock_client.request.call_count == 1


def test_release_card_search_unavailable_number_stays_blank_flag(
    client: TestClient, cardsight_configured: None
) -> None:
    created = _create_shallow_hoops(client)
    card_set_id = created["card_set"]["id"]

    def handler(method, url, **kwargs):
        return _http_response(
            200,
            {
                "cards": [
                    {
                        "id": "card-no-num",
                        "name": "Mystery Player",
                        "setName": "Base Set",
                        "releaseName": "NBA Hoops",
                        "releaseYear": "2025-26",
                        "releaseId": "rel-hoops-enrich",
                    }
                ]
            },
        )

    patcher, _ = _patch_httpx(handler)
    with patcher:
        response = client.get(
            f"/api/card-sets/{card_set_id}/cards/search?player=Mystery"
        )
        assert response.status_code == 200
        card = response.json()["results"][0]
        assert card["card_number_available"] is False
        assert card["card_number"] in {"", "—"}


def test_release_card_search_requires_query(client: TestClient) -> None:
    created = _create_shallow_hoops(client)
    card_set_id = created["card_set"]["id"]
    response = client.get(f"/api/card-sets/{card_set_id}/cards/search?player=M")
    assert response.status_code == 400


def test_enrich_not_called_on_collection_get(client: TestClient) -> None:
    created = _create_shallow_hoops(client)
    with patch(
        "app.services.card_set_enrichment.fetch_release_enrichment_payloads"
    ) as mocked:
        response = client.get(f"/api/collections/{created['id']}")
        assert response.status_code == 200
        mocked.assert_not_called()
