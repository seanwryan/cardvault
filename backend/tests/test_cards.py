"""Tests for card CRUD endpoints."""

from typing import Any

from fastapi.testclient import TestClient


def test_create_card(client: TestClient, sample_card_payload: dict[str, Any]) -> None:
    """POST /api/cards should create a card and return 201."""
    response = client.post("/api/cards", json=sample_card_payload)
    assert response.status_code == 201

    data = response.json()
    assert data["id"]
    assert data["sport"] == "baseball"
    assert data["player_name"] == "Mike Trout"
    assert data["quantity"] == 1
    assert data["rookie_card"] is True
    assert data["created_at"]
    assert data["updated_at"]


def test_create_card_defaults_quantity(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """Quantity should default to 1 when omitted."""
    payload = {k: v for k, v in sample_card_payload.items() if k != "quantity"}
    response = client.post("/api/cards", json=payload)
    assert response.status_code == 201
    assert response.json()["quantity"] == 1


def test_create_card_rejects_zero_quantity(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """Quantity must be greater than zero."""
    sample_card_payload["quantity"] = 0
    response = client.post("/api/cards", json=sample_card_payload)
    assert response.status_code == 422


def test_create_card_rejects_negative_price(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """Monetary values must never be negative."""
    sample_card_payload["purchase_price"] = "-5.00"
    response = client.post("/api/cards", json=sample_card_payload)
    assert response.status_code == 422


def test_create_card_accepts_basketball(client: TestClient) -> None:
    """Sport must accept basketball from the start."""
    payload = {
        "sport": "basketball",
        "player_name": "LeBron James",
        "year": 2003,
        "manufacturer": "Upper Deck",
        "set_name": "Exquisite",
        "card_number": "1",
        "team": "Cleveland Cavaliers",
        "rookie_card": True,
    }
    response = client.post("/api/cards", json=payload)
    assert response.status_code == 201
    assert response.json()["sport"] == "basketball"


def test_create_card_rejects_unsupported_sport(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """Unsupported sports should be rejected until explicitly added."""
    sample_card_payload["sport"] = "football"
    response = client.post("/api/cards", json=sample_card_payload)
    assert response.status_code == 422


def test_list_cards(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """GET /api/cards should return created cards."""
    client.post("/api/cards", json=sample_card_payload)
    response = client.get("/api/cards")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["player_name"] == "Mike Trout"


def test_list_cards_filter_by_sport(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """GET /api/cards?sport= should filter results."""
    client.post("/api/cards", json=sample_card_payload)

    basketball_payload = {
        **sample_card_payload,
        "sport": "basketball",
        "player_name": "Stephen Curry",
        "year": 2009,
        "team": "Golden State Warriors",
        "set_name": "Chrome",
        "card_number": "101",
    }
    client.post("/api/cards", json=basketball_payload)

    response = client.get("/api/cards", params={"sport": "baseball"})
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["sport"] == "baseball"


def test_list_cards_filter_by_player_and_rookie(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """Filters for player_name and rookie_card should work together."""
    client.post("/api/cards", json=sample_card_payload)

    non_rookie = {
        **sample_card_payload,
        "player_name": "Mike Trout",
        "year": 2012,
        "card_number": "1",
        "set_name": "Series 1",
        "rookie_card": False,
    }
    client.post("/api/cards", json=non_rookie)

    response = client.get(
        "/api/cards",
        params={"player_name": "trout", "rookie_card": True},
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["rookie_card"] is True
    assert data[0]["year"] == 2011


def test_list_cards_pagination(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """limit and offset should paginate results."""
    for i in range(3):
        payload = {
            **sample_card_payload,
            "card_number": f"US{i}",
            "player_name": f"Player {i}",
        }
        client.post("/api/cards", json=payload)

    response = client.get("/api/cards", params={"limit": 2, "offset": 0})
    assert response.status_code == 200
    assert len(response.json()) == 2

    response = client.get("/api/cards", params={"limit": 2, "offset": 2})
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_get_card(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """GET /api/cards/{id} should return the created card."""
    created = client.post("/api/cards", json=sample_card_payload).json()
    response = client.get(f"/api/cards/{created['id']}")
    assert response.status_code == 200
    assert response.json()["id"] == created["id"]


def test_get_card_not_found(client: TestClient) -> None:
    """GET /api/cards/{id} should return 404 for missing cards."""
    response = client.get("/api/cards/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_update_card(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """PATCH /api/cards/{id} should apply partial updates."""
    created = client.post("/api/cards", json=sample_card_payload).json()
    response = client.patch(
        f"/api/cards/{created['id']}",
        json={"estimated_value": "500.00", "notes": "Updated notes"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["estimated_value"] == "500.00"
    assert data["notes"] == "Updated notes"
    assert data["player_name"] == "Mike Trout"


def test_update_card_not_found(client: TestClient) -> None:
    """PATCH /api/cards/{id} should return 404 for missing cards."""
    response = client.patch(
        "/api/cards/00000000-0000-0000-0000-000000000000",
        json={"notes": "noop"},
    )
    assert response.status_code == 404


def test_delete_card(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """DELETE /api/cards/{id} should remove the card."""
    created = client.post("/api/cards", json=sample_card_payload).json()
    response = client.delete(f"/api/cards/{created['id']}")
    assert response.status_code == 204

    get_response = client.get(f"/api/cards/{created['id']}")
    assert get_response.status_code == 404


def test_delete_card_not_found(client: TestClient) -> None:
    """DELETE /api/cards/{id} should return 404 for missing cards."""
    response = client.delete("/api/cards/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404
