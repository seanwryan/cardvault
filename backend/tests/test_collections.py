"""Tests for collection folder hierarchy endpoints."""

from typing import Any, Optional

from fastapi.testclient import TestClient


def _create_collection(
    client: TestClient,
    name: str,
    *,
    parent_id: Optional[str] = None,
    description: Optional[str] = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"name": name}
    if parent_id is not None:
        payload["parent_id"] = parent_id
    if description is not None:
        payload["description"] = description
    response = client.post("/api/collections", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_create_root_collection(client: TestClient) -> None:
    """POST /api/collections creates a root folder."""
    data = _create_collection(client, "Baseball", description="Baseball cards")
    assert data["name"] == "Baseball"
    assert data["parent_id"] is None
    assert data["direct_card_count"] == 0
    assert data["child_count"] == 0


def test_create_nested_collection(client: TestClient) -> None:
    """Collections can nest under a parent."""
    root = _create_collection(client, "Baseball")
    child = _create_collection(client, "Yankees", parent_id=root["id"])
    assert child["parent_id"] == root["id"]

    parent = client.get(f"/api/collections/{root['id']}").json()
    assert parent["child_count"] == 1


def test_list_collection_tree(client: TestClient) -> None:
    """GET /api/collections/tree returns nested children."""
    baseball = _create_collection(client, "Baseball")
    _create_collection(client, "Yankees", parent_id=baseball["id"])
    _create_collection(client, "Basketball")

    response = client.get("/api/collections/tree")
    assert response.status_code == 200
    tree = response.json()["collections"]
    assert len(tree) == 2
    names = {node["name"] for node in tree}
    assert names == {"Baseball", "Basketball"}

    baseball_node = next(node for node in tree if node["name"] == "Baseball")
    assert len(baseball_node["children"]) == 1
    assert baseball_node["children"][0]["name"] == "Yankees"


def test_assign_card_to_collection(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """Cards can be created inside a collection."""
    folder = _create_collection(client, "Basketball")
    sample_card_payload["collection_id"] = folder["id"]
    response = client.post("/api/cards", json=sample_card_payload)
    assert response.status_code == 201
    assert response.json()["collection_id"] == folder["id"]

    folder_after = client.get(f"/api/collections/{folder['id']}").json()
    assert folder_after["direct_card_count"] == 1


def test_filter_cards_by_collection(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """GET /api/cards?collection_id= filters correctly."""
    folder = _create_collection(client, "Trade Box")
    sample_card_payload["collection_id"] = folder["id"]
    client.post("/api/cards", json=sample_card_payload)

    other = {**sample_card_payload, "player_name": "Other Player", "collection_id": None}
    client.post("/api/cards", json=other)

    response = client.get("/api/cards", params={"collection_id": folder["id"]})
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["player_name"] == "Mike Trout"


def test_list_unfiled_cards(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """GET /api/cards?unfiled=true returns cards without a collection."""
    folder = _create_collection(client, "Filed")
    filed = {**sample_card_payload, "collection_id": folder["id"]}
    client.post("/api/cards", json=filed)

    unfiled = {**sample_card_payload, "player_name": "Unfiled Player"}
    client.post("/api/cards", json=unfiled)

    response = client.get("/api/cards", params={"unfiled": True})
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["player_name"] == "Unfiled Player"
    assert data[0]["collection_id"] is None


def test_reject_collection_id_with_unfiled(
    client: TestClient,
) -> None:
    """collection_id and unfiled=true cannot be combined."""
    folder = _create_collection(client, "Somewhere")
    response = client.get(
        "/api/cards",
        params={"collection_id": folder["id"], "unfiled": True},
    )
    assert response.status_code == 400


def test_reject_nonexistent_collection_id(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """Creating a card with a missing collection_id returns 404."""
    sample_card_payload["collection_id"] = "00000000-0000-0000-0000-000000000000"
    response = client.post("/api/cards", json=sample_card_payload)
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_reject_collection_as_own_parent(client: TestClient) -> None:
    """A collection cannot be its own parent."""
    folder = _create_collection(client, "Self")
    response = client.patch(
        f"/api/collections/{folder['id']}",
        json={"parent_id": folder["id"]},
    )
    assert response.status_code == 400
    assert "own parent" in response.json()["detail"].lower()


def test_reject_circular_nesting(client: TestClient) -> None:
    """Moving a parent under a descendant is rejected."""
    root = _create_collection(client, "Root")
    child = _create_collection(client, "Child", parent_id=root["id"])
    grandchild = _create_collection(client, "Grandchild", parent_id=child["id"])

    response = client.patch(
        f"/api/collections/{root['id']}",
        json={"parent_id": grandchild["id"]},
    )
    assert response.status_code == 400
    assert "circular" in response.json()["detail"].lower()


def test_prevent_delete_nonempty_collection(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """DELETE returns 409 when the collection has cards or children."""
    folder = _create_collection(client, "Busy")
    sample_card_payload["collection_id"] = folder["id"]
    client.post("/api/cards", json=sample_card_payload)

    response = client.delete(f"/api/collections/{folder['id']}")
    assert response.status_code == 409
    assert "cannot delete" in response.json()["detail"].lower()

    parent = _create_collection(client, "Parent")
    _create_collection(client, "Kid", parent_id=parent["id"])
    response = client.delete(f"/api/collections/{parent['id']}")
    assert response.status_code == 409


def test_delete_empty_leaf_collection(client: TestClient) -> None:
    """Empty leaf collections can be deleted."""
    folder = _create_collection(client, "Empty Leaf")
    response = client.delete(f"/api/collections/{folder['id']}")
    assert response.status_code == 204

    missing = client.get(f"/api/collections/{folder['id']}")
    assert missing.status_code == 404


def test_list_cards_in_collection_endpoint(
    client: TestClient,
    sample_card_payload: dict[str, Any],
) -> None:
    """GET /api/collections/{id}/cards returns direct cards."""
    folder = _create_collection(client, "Endpoint Folder")
    sample_card_payload["collection_id"] = folder["id"]
    client.post("/api/cards", json=sample_card_payload)

    response = client.get(f"/api/collections/{folder['id']}/cards")
    assert response.status_code == 200
    assert len(response.json()) == 1
