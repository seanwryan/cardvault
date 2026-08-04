"""Tests for catalog search, valuation, and provenance."""

from typing import Any

from fastapi.testclient import TestClient


def test_catalog_search_finds_iverson(client: TestClient) -> None:
    response = client.get(
        "/api/catalog/search",
        params={"q": "1996 Topps Allen Iverson 171"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["count"] >= 1
    match = data["results"][0]
    assert match["player_name"] == "Allen Iverson"
    assert match["year"] == 1996
    assert match["card_number"] == "171"
    assert match["provider"] == "mock"
    assert match["available_price_estimates"]["ungraded"] is not None


def test_catalog_search_no_matches(client: TestClient) -> None:
    response = client.get(
        "/api/catalog/search",
        params={"q": "zzzz-not-a-real-card-xyz"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 0
    assert data["results"] == []


def test_get_catalog_card(client: TestClient) -> None:
    response = client.get(
        "/api/catalog/cards/mock/mock-bball-iverson-1996-topps-171"
    )
    assert response.status_code == 200
    data = response.json()
    assert data["player_name"] == "Allen Iverson"
    assert data["sport"] == "basketball"
    assert data["rookie_card"] is True


def test_get_unknown_catalog_card(client: TestClient) -> None:
    response = client.get("/api/catalog/cards/mock/does-not-exist")
    assert response.status_code == 404


def test_ungraded_valuation(client: TestClient) -> None:
    response = client.get(
        "/api/catalog/cards/mock/mock-bball-iverson-1996-topps-171/valuation",
        params={"condition": "Near Mint"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["currency"] == "USD"
    assert data["source"] == "mock"
    assert data["estimated_value"] == "85.00"
    assert data["valuation_type"] == "ungraded_estimate"
    assert data["confidence"]
    assert data["explanation"]


def test_graded_valuation(client: TestClient) -> None:
    response = client.get(
        "/api/catalog/cards/mock/mock-bball-iverson-1996-topps-171/valuation",
        params={"grading_company": "PSA", "grade": "10"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["estimated_value"] == "1800.00"
    assert data["valuation_type"] == "graded_estimate"
    assert data["grading_company"] == "PSA"
    assert data["grade"] == "10"


def test_create_card_from_catalog_match(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    payload = {
        **sample_card_payload,
        "sport": "basketball",
        "player_name": "Allen Iverson",
        "year": 1996,
        "manufacturer": "Topps",
        "set_name": "Topps",
        "card_number": "171",
        "team": "Philadelphia 76ers",
        "rookie_card": True,
        "catalog_provider": "mock",
        "catalog_card_id": "mock-bball-iverson-1996-topps-171",
        "estimated_value": "85.00",
        "valuation_source": "mock",
        "valuation_confidence": "medium",
        "valuation_is_manual": False,
    }
    response = client.post("/api/cards", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["catalog_provider"] == "mock"
    assert data["catalog_card_id"] == "mock-bball-iverson-1996-topps-171"
    assert data["valuation_source"] == "mock"
    assert data["valuation_is_manual"] is False
    assert data["valuation_updated_at"] is not None


def test_save_valuation_provenance(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    payload = {
        **sample_card_payload,
        "estimated_value": "250.00",
        "valuation_source": "mock",
        "valuation_confidence": "high",
        "valuation_is_manual": False,
    }
    created = client.post("/api/cards", json=payload).json()
    assert created["valuation_is_manual"] is False
    assert created["valuation_source"] == "mock"
    assert created["valuation_confidence"] == "high"


def test_manual_estimated_value_marked_manual(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    created = client.post(
        "/api/cards",
        json={
            **sample_card_payload,
            "estimated_value": "85.00",
            "valuation_source": "mock",
            "valuation_confidence": "medium",
            "valuation_is_manual": False,
        },
    ).json()

    updated = client.patch(
        f"/api/cards/{created['id']}",
        json={"estimated_value": "120.00"},
    )
    assert updated.status_code == 200
    data = updated.json()
    assert data["estimated_value"] == "120.00"
    assert data["valuation_is_manual"] is True


def test_create_card_without_catalog_data(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    response = client.post("/api/cards", json=sample_card_payload)
    assert response.status_code == 201
    data = response.json()
    assert data["catalog_provider"] is None
    assert data["catalog_card_id"] is None
    assert data["valuation_is_manual"] is True  # estimated_value present without source
    assert data["estimated_value"] == "350.00"


def test_create_card_without_estimated_value(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    payload = {**sample_card_payload, "estimated_value": None, "purchase_price": None}
    response = client.post("/api/cards", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["estimated_value"] is None
    assert data["valuation_is_manual"] is False
    assert data["valuation_source"] is None
