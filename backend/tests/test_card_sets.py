"""Phase 3A tests: provider-backed set collections."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.card_set import CardSet
from app.models.collection import Collection
from app.services import api_usage


API_KEY = "test-cardsight-key-set-search-012345"


def _http_response(status_code: int, payload: Any = None) -> httpx.Response:
    request = httpx.Request("GET", "https://api.cardsight.ai/v1/catalog/releases")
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


def test_manual_collection_still_works(client: TestClient) -> None:
    response = client.post("/api/collections", json={"name": "Basketball"})
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Basketball"
    assert data["collection_type"] == "manual"
    assert data["card_set_id"] is None


def test_existing_collections_default_manual(client: TestClient) -> None:
    created = client.post("/api/collections", json={"name": "Root"}).json()
    fetched = client.get(f"/api/collections/{created['id']}").json()
    assert fetched["collection_type"] == "manual"


def test_card_set_creation_via_from_card_set(client: TestClient) -> None:
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    response = client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent["id"],
            "provider": "cardsight",
            "provider_release_id": "rel-hoops-2025",
            "display_name": "2025-26 Topps NBA Hoops",
            "year": "2025-26",
            "sport": "Basketball",
            "league": "NBA",
            "manufacturer": "Topps",
            "brand": "NBA Hoops",
            "expected_card_count": 300,
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["collection_type"] == "set"
    assert data["card_set"]["display_name"] == "2025-26 Topps NBA Hoops"
    assert data["card_set"]["provider"] == "cardsight"
    assert data["name"] == "2025-26 Topps NBA Hoops"


def test_duplicate_provider_identity_prevented(
    client: TestClient, db_session: Session
) -> None:
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    payload = {
        "parent_id": parent["id"],
        "provider": "cardsight",
        "provider_release_id": "rel-dup-1",
        "display_name": "Dup Release",
        "year": "2024",
    }
    assert client.post("/api/collections/from-card-set", json=payload).status_code == 201
    # Creating under another parent reuses CardSet — only one CardSet row.
    other = client.post("/api/collections", json={"name": "Other"}).json()
    payload["parent_id"] = other["id"]
    assert client.post("/api/collections/from-card-set", json=payload).status_code == 201
    from sqlalchemy import func, select

    count = db_session.scalar(
        select(func.count()).select_from(CardSet).where(
            CardSet.provider_release_id == "rel-dup-1"
        )
    )
    assert count == 1


def test_same_set_under_same_parent_conflicts(client: TestClient) -> None:
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    payload = {
        "parent_id": parent["id"],
        "provider": "cardsight",
        "provider_release_id": "rel-conflict",
        "display_name": "Conflict Release",
    }
    assert client.post("/api/collections/from-card-set", json=payload).status_code == 201
    again = client.post("/api/collections/from-card-set", json=payload)
    assert again.status_code == 409
    assert again.json()["detail"]["existing_collection_id"]


def test_reuse_card_set_under_different_parent(
    client: TestClient, db_session: Session
) -> None:
    a = client.post("/api/collections", json={"name": "A"}).json()
    b = client.post("/api/collections", json={"name": "B"}).json()
    payload = {
        "provider": "cardsight",
        "provider_release_id": "rel-reuse",
        "display_name": "Reusable",
    }
    first = client.post(
        "/api/collections/from-card-set", json={**payload, "parent_id": a["id"]}
    ).json()
    second = client.post(
        "/api/collections/from-card-set", json={**payload, "parent_id": b["id"]}
    ).json()
    assert first["card_set_id"] == second["card_set_id"]
    assert first["id"] != second["id"]


def test_rename_collection_keeps_card_set_identity(client: TestClient) -> None:
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    created = client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent["id"],
            "provider": "cardsight",
            "provider_release_id": "rel-rename",
            "display_name": "Original Name",
            "year": "2025",
        },
    ).json()
    card_set_id = created["card_set_id"]
    updated = client.patch(
        f"/api/collections/{created['id']}",
        json={"name": "My Hoops Binder"},
    ).json()
    assert updated["name"] == "My Hoops Binder"
    assert updated["card_set_id"] == card_set_id
    assert updated["card_set"]["display_name"] == "Original Name"


def test_local_set_search_no_external_call(
    client: TestClient, cardsight_configured: None
) -> None:
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent["id"],
            "provider": "cardsight",
            "provider_release_id": "rel-local-search",
            "display_name": "2025-26 Topps NBA Hoops",
            "manufacturer": "Topps",
        },
    )
    patched, mock_client = _patch_httpx(lambda *_a, **_k: _http_response(500))
    with patched:
        response = client.get("/api/card-sets/search", params={"q": "NBA Hoops"})
    assert response.status_code == 200
    data = response.json()
    assert data["provider"] == "local"
    assert data["external_call_made"] is False
    assert any("Hoops" in item["display_name"] for item in data["items"])
    assert mock_client.request.call_count == 0


def test_external_search_requires_explicit_endpoint(
    client: TestClient, cardsight_configured: None
) -> None:
    releases = [
        {
            "id": "rel-ext-1",
            "type": "release",
            "name": "2025-26 Topps NBA Hoops",
            "year": "2025-26",
            "manufacturer": "Topps",
            "sport": "Basketball",
            "league": "NBA",
            "cardCount": 300,
        }
    ]

    def handler(_method: str, url: str, **_kwargs: Any) -> httpx.Response:
        if "releases" in url:
            return _http_response(200, {"data": releases})
        return _http_response(200, {"data": []})

    patched, mock_client = _patch_httpx(handler)
    with patched:
        local = client.get("/api/card-sets/search", params={"q": "Hoops"})
        external = client.get(
            "/api/card-sets/providers/cardsight/search",
            params={"q": "NBA Hoops"},
        )
    assert local.json()["external_call_made"] is False
    assert external.status_code == 200
    body = external.json()
    assert body["external_call_made"] is True
    assert body["items"][0]["provider"] == "cardsight"
    assert body["items"][0]["result_kind"] == "release"
    assert body["items"][0]["display_name"] == "2025-26 Topps NBA Hoops"
    assert mock_client.request.call_count == 1


def test_cached_external_search_no_new_call(
    client: TestClient, cardsight_configured: None
) -> None:
    def handler(_method: str, url: str, **_kwargs: Any) -> httpx.Response:
        return _http_response(
            200,
            {
                "results": [
                    {
                        "id": "rel-cache-1",
                        "type": "release",
                        "name": "Cached Release",
                        "year": "2024",
                    }
                ]
            },
        )

    patched, mock_client = _patch_httpx(handler)
    with patched:
        first = client.get(
            "/api/card-sets/providers/cardsight/search", params={"q": "Cached Rel"}
        )
        second = client.get(
            "/api/card-sets/providers/cardsight/search", params={"q": "Cached Rel"}
        )
    assert first.json()["external_call_made"] is True
    assert second.json()["cached"] is True
    assert second.json()["external_call_made"] is False
    assert mock_client.request.call_count == 1


def test_budget_blocked_search(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    db_session: Session,
) -> None:
    monkeypatch.setenv("CARDSIGHT_API_KEY", API_KEY)
    monkeypatch.setenv("CARDSIGHT_MONTHLY_CALL_BUDGET", "0")
    get_settings.cache_clear()
    patched, mock_client = _patch_httpx(lambda *_a, **_k: _http_response(200, []))
    with patched:
        response = client.get(
            "/api/card-sets/providers/cardsight/search",
            params={"q": "Topps Chrome"},
        )
    assert response.status_code == 429
    assert response.json()["detail"]["code"] == "cardsight_monthly_budget_reached"
    assert mock_client.request.call_count == 0
    get_settings.cache_clear()


def test_create_from_selected_result_no_provider_call(
    client: TestClient, cardsight_configured: None
) -> None:
    """When create payload already has important fields, skip enrichment HTTP."""
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    patched, mock_client = _patch_httpx(lambda *_a, **_k: _http_response(500))
    with patched:
        response = client.post(
            "/api/collections/from-card-set",
            json={
                "parent_id": parent["id"],
                "provider": "cardsight",
                "provider_release_id": "rel-selected",
                "display_name": "Selected Release",
                "year": "2025-26",
                "manufacturer": "Topps",
                "sport": "Basketball",
                "brand": "NBA Hoops",
                "expected_card_count": 300,
            },
        )
    assert response.status_code == 201
    assert mock_client.request.call_count == 0


def test_create_enriches_when_important_fields_missing(
    client: TestClient, cardsight_configured: None
) -> None:
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()

    def handler(method, url, **kwargs):
        path = str(url)
        if "/v1/catalog/releases/rel-shallow" in path and "/cards" not in path:
            return _http_response(
                200,
                {
                    "id": "rel-shallow",
                    "name": "NBA Hoops",
                    "year": "2025-26",
                    "manufacturerId": "m1",
                    "segmentId": "s1",
                    "sets": [{"name": "Base Set", "cardCount": 300}],
                },
            )
        if "/manufacturers" in path:
            return _http_response(200, {"manufacturers": [{"id": "m1", "name": "Topps"}]})
        if "/segments" in path:
            return _http_response(200, {"segments": [{"id": "s1", "name": "Basketball"}]})
        return _http_response(404, {"error": "unexpected"})

    patched, mock_client = _patch_httpx(handler)
    with patched:
        response = client.post(
            "/api/collections/from-card-set",
            json={
                "parent_id": parent["id"],
                "provider": "cardsight",
                "provider_release_id": "rel-shallow",
                "display_name": "NBA Hoops",
                "year": "2025-26",
            },
        )
    assert response.status_code == 201
    assert mock_client.request.call_count >= 1
    assert response.json()["card_set"]["manufacturer"] == "Topps"


def test_collection_detail_includes_set_metadata(client: TestClient) -> None:
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    created = client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent["id"],
            "provider": "cardsight",
            "provider_release_id": "rel-meta",
            "display_name": "Meta Release",
            "manufacturer": "Topps",
            "expected_card_count": 100,
        },
    ).json()
    detail = client.get(f"/api/collections/{created['id']}").json()
    assert detail["card_set"]["manufacturer"] == "Topps"
    assert detail["card_set"]["expected_card_count"] == 100


def test_manual_set_fallback(client: TestClient) -> None:
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    response = client.post(
        "/api/collections/from-manual-set",
        json={
            "parent_id": parent["id"],
            "display_name": "My Custom Binder Set",
            "year": "2024",
            "manufacturer": "Panini",
            "sport": "Basketball",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["collection_type"] == "set"
    assert data["card_set"]["provider"] == "manual"


def test_delete_collection_keeps_shared_card_set(
    client: TestClient, db_session: Session
) -> None:
    a = client.post("/api/collections", json={"name": "A"}).json()
    b = client.post("/api/collections", json={"name": "B"}).json()
    payload = {
        "provider": "cardsight",
        "provider_release_id": "rel-keep",
        "display_name": "Keep Me",
    }
    first = client.post(
        "/api/collections/from-card-set", json={**payload, "parent_id": a["id"]}
    ).json()
    second = client.post(
        "/api/collections/from-card-set", json={**payload, "parent_id": b["id"]}
    ).json()
    card_set_id = first["card_set_id"]
    assert client.delete(f"/api/collections/{first['id']}").status_code == 204
    remaining = client.get(f"/api/collections/{second['id']}").json()
    assert remaining["card_set_id"] == card_set_id
    assert db_session.get(CardSet, card_set_id) is not None


def test_circular_validation_intact(client: TestClient) -> None:
    root = client.post("/api/collections", json={"name": "Root"}).json()
    child = client.post(
        "/api/collections", json={"name": "Child", "parent_id": root["id"]}
    ).json()
    bad = client.patch(
        f"/api/collections/{root['id']}",
        json={"parent_id": child["id"]},
    )
    assert bad.status_code == 400
