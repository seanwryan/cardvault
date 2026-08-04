"""Phase 2 tests: personal fields, search, integrations, export."""

from __future__ import annotations

import csv
import io
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services import integration_runs as runs


def _create_card(client: TestClient, payload: dict[str, Any], **overrides: Any) -> dict:
    body = {**payload, **overrides}
    response = client.post("/api/cards", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_default_quantity_is_one(client: TestClient, sample_card_payload: dict[str, Any]) -> None:
    payload = {**sample_card_payload}
    payload.pop("quantity", None)
    data = _create_card(client, payload)
    assert data["quantity"] == 1


def test_quantity_below_one_rejected(
    client: TestClient, sample_card_payload: dict[str, Any]
) -> None:
    response = client.post("/api/cards", json={**sample_card_payload, "quantity": 0})
    assert response.status_code == 422


def test_negative_purchase_price_rejected(
    client: TestClient, sample_card_payload: dict[str, Any]
) -> None:
    response = client.post(
        "/api/cards", json={**sample_card_payload, "purchase_price": "-1.00"}
    )
    assert response.status_code == 422


def test_create_card_with_new_fields(
    client: TestClient, sample_card_payload: dict[str, Any]
) -> None:
    data = _create_card(
        client,
        sample_card_payload,
        favorite=True,
        for_trade=True,
        for_sale=False,
        wishlist=True,
        purchase_date="2024-05-01",
        condition="near_mint",
        storage_location="Binder A",
        notes="PC copy",
    )
    assert data["favorite"] is True
    assert data["for_trade"] is True
    assert data["wishlist"] is True
    assert data["purchase_date"] == "2024-05-01"
    assert data["condition"] == "near_mint"
    assert data["storage_location"] == "Binder A"
    assert data["notes"] == "PC copy"


def test_patch_status_fields(
    client: TestClient, sample_card_payload: dict[str, Any]
) -> None:
    created = _create_card(client, sample_card_payload)
    updated = client.patch(
        f"/api/cards/{created['id']}",
        json={"favorite": True, "for_trade": True, "for_sale": True},
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["favorite"] is True
    assert body["for_trade"] is True
    assert body["for_sale"] is True


def test_notes_and_storage_persist(
    client: TestClient, sample_card_payload: dict[str, Any]
) -> None:
    created = _create_card(client, sample_card_payload)
    updated = client.patch(
        f"/api/cards/{created['id']}",
        json={"notes": "Shelf note", "storage_location": "Box 2"},
    ).json()
    assert updated["notes"] == "Shelf note"
    assert updated["storage_location"] == "Box 2"
    fetched = client.get(f"/api/cards/{created['id']}").json()
    assert fetched["notes"] == "Shelf note"


def test_existing_cards_readable_after_new_fields(
    client: TestClient, sample_card_payload: dict[str, Any]
) -> None:
    created = _create_card(client, sample_card_payload)
    fetched = client.get(f"/api/cards/{created['id']}")
    assert fetched.status_code == 200
    data = fetched.json()
    assert data["favorite"] is False
    assert data["for_trade"] is False
    assert data["wishlist"] is False


def test_search_by_player(client: TestClient, sample_card_payload: dict[str, Any]) -> None:
    _create_card(client, sample_card_payload, player_name="Mike Trout")
    _create_card(client, sample_card_payload, player_name="Shohei Ohtani", card_number="1")
    response = client.get("/api/cards/search", params={"q": "Trout"})
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["player_name"] == "Mike Trout"


def test_search_by_set(client: TestClient, sample_card_payload: dict[str, Any]) -> None:
    _create_card(client, sample_card_payload, set_name="Chrome")
    response = client.get("/api/cards/search", params={"set_name": "Chrome"})
    assert response.json()["total"] >= 1


def test_filter_favorite(client: TestClient, sample_card_payload: dict[str, Any]) -> None:
    _create_card(client, sample_card_payload, favorite=True)
    _create_card(client, sample_card_payload, favorite=False, card_number="X2")
    data = client.get("/api/cards/search", params={"favorite": True}).json()
    assert data["total"] == 1
    assert data["items"][0]["favorite"] is True


def test_filter_for_trade(client: TestClient, sample_card_payload: dict[str, Any]) -> None:
    _create_card(client, sample_card_payload, for_trade=True)
    data = client.get("/api/cards/search", params={"for_trade": True}).json()
    assert data["total"] == 1


def test_filter_condition(client: TestClient, sample_card_payload: dict[str, Any]) -> None:
    _create_card(client, sample_card_payload, condition="mint")
    data = client.get("/api/cards/search", params={"condition": "mint"}).json()
    assert data["total"] == 1


def test_filter_storage_location(
    client: TestClient, sample_card_payload: dict[str, Any]
) -> None:
    _create_card(client, sample_card_payload, storage_location="Vault Drawer")
    data = client.get(
        "/api/cards/search", params={"storage_location": "Vault"}
    ).json()
    assert data["total"] == 1


def test_filter_graded(client: TestClient, sample_card_payload: dict[str, Any]) -> None:
    _create_card(
        client,
        sample_card_payload,
        grading_company="PSA",
        grade="10",
        card_number="G1",
    )
    _create_card(client, sample_card_payload, card_number="G2")
    data = client.get("/api/cards/search", params={"graded": True}).json()
    assert data["total"] == 1
    assert data["items"][0]["grading_company"] == "PSA"


def test_sorting_allowlist(client: TestClient, sample_card_payload: dict[str, Any]) -> None:
    _create_card(client, sample_card_payload, player_name="Zebra", card_number="S1")
    _create_card(client, sample_card_payload, player_name="Alpha", card_number="S2")
    data = client.get(
        "/api/cards/search",
        params={"sort": "player_name", "order": "asc"},
    ).json()
    names = [item["player_name"] for item in data["items"]]
    assert names == sorted(names)
    bad = client.get("/api/cards/search", params={"sort": "drop_table"})
    assert bad.status_code == 400


def test_pagination_returns_total(
    client: TestClient, sample_card_payload: dict[str, Any]
) -> None:
    for i in range(3):
        _create_card(client, sample_card_payload, card_number=f"P{i}")
    data = client.get("/api/cards/search", params={"limit": 2, "offset": 0}).json()
    assert data["total"] == 3
    assert data["limit"] == 2
    assert len(data["items"]) == 2


def test_quantity_increment(
    client: TestClient, sample_card_payload: dict[str, Any]
) -> None:
    created = _create_card(client, sample_card_payload, quantity=2)
    updated = client.patch(
        f"/api/cards/{created['id']}", json={"quantity": 3}
    ).json()
    assert updated["quantity"] == 3


def test_quantity_cannot_decrement_below_one(
    client: TestClient, sample_card_payload: dict[str, Any]
) -> None:
    created = _create_card(client, sample_card_payload, quantity=1)
    response = client.patch(f"/api/cards/{created['id']}", json={"quantity": 0})
    assert response.status_code == 422
    still = client.get(f"/api/cards/{created['id']}").json()
    assert still["quantity"] == 1


def test_favorite_toggle_persists(
    client: TestClient, sample_card_payload: dict[str, Any]
) -> None:
    created = _create_card(client, sample_card_payload)
    client.patch(f"/api/cards/{created['id']}", json={"favorite": True})
    assert client.get(f"/api/cards/{created['id']}").json()["favorite"] is True


def test_start_complete_successful_run(db_session: Session) -> None:
    run = runs.start_run(
        db_session,
        integration_name="Test",
        integration_type="unit_test",
        direction="inbound",
        source_system="A",
        target_system="B",
    )
    runs.update_counts(db_session, run, received_count=1, created_count=1, commit=False)
    completed = runs.complete_run(db_session, run)
    assert completed.status == "completed"


def test_complete_with_warnings(db_session: Session) -> None:
    run = runs.start_run(
        db_session,
        integration_name="Warn",
        integration_type="unit_test",
        direction="inbound",
        source_system="A",
        target_system="B",
    )
    runs.record_item(
        db_session,
        run,
        status=runs.ITEM_STATUS_WARNING,
        warning_message="soft issue",
        commit=False,
    )
    completed = runs.complete_run(db_session, run)
    assert completed.status == "completed_with_warnings"
    assert completed.warning_count == 1


def test_fail_run(db_session: Session) -> None:
    run = runs.start_run(
        db_session,
        integration_name="Fail",
        integration_type="unit_test",
        direction="inbound",
        source_system="A",
        target_system="B",
    )
    failed = runs.fail_run(db_session, run, error_summary="boom")
    assert failed.status == "failed"
    assert failed.error_summary == "boom"


def test_record_failed_row_item(db_session: Session) -> None:
    run = runs.start_run(
        db_session,
        integration_name="Rows",
        integration_type="unit_test",
        direction="inbound",
        source_system="A",
        target_system="B",
        commit=False,
    )
    item = runs.record_item(
        db_session,
        run,
        status=runs.ITEM_STATUS_FAILED,
        row_number=4,
        error_code="bad_row",
        error_message="invalid",
        commit=True,
    )
    assert item.status == "failed"
    assert run.failed_count == 1


def test_counts_reconcile(db_session: Session) -> None:
    run = runs.start_run(
        db_session,
        integration_name="Counts",
        integration_type="unit_test",
        direction="inbound",
        source_system="A",
        target_system="B",
        commit=False,
    )
    runs.update_counts(
        db_session,
        run,
        received_count=5,
        created_count=2,
        skipped_count=2,
        failed_count=1,
        commit=False,
    )
    completed = runs.complete_run(db_session, run)
    assert completed.received_count == 5
    assert completed.status == "completed_with_warnings"


def test_integration_list_filtering(client: TestClient, db_session: Session) -> None:
    runs.start_run(
        db_session,
        integration_name="Filter Me",
        integration_type="catalog_import",
        direction="inbound",
        source_system="CSV",
        target_system="CardVault",
    )
    response = client.get(
        "/api/integrations/runs",
        params={"integration_type": "catalog_import", "direction": "inbound"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 1
    assert data["items"][0]["integration_type"] == "catalog_import"


def test_integration_detail(client: TestClient, db_session: Session) -> None:
    run = runs.start_run(
        db_session,
        integration_name="Detail",
        integration_type="unit_test",
        direction="outbound",
        source_system="CardVault",
        target_system="CSV",
    )
    runs.complete_run(db_session, run)
    detail = client.get(f"/api/integrations/runs/{run.id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["id"] == run.id
    assert "recent_issues" in body


def test_run_item_pagination(client: TestClient, db_session: Session) -> None:
    run = runs.start_run(
        db_session,
        integration_name="Items",
        integration_type="unit_test",
        direction="inbound",
        source_system="A",
        target_system="B",
        commit=False,
    )
    for i in range(3):
        runs.record_item(
            db_session,
            run,
            status=runs.ITEM_STATUS_FAILED,
            row_number=i + 1,
            error_message=f"err {i}",
            commit=False,
        )
    runs.complete_run(db_session, run, commit=True)
    page = client.get(
        f"/api/integrations/runs/{run.id}/items",
        params={"limit": 2, "offset": 0},
    ).json()
    assert page["total"] == 3
    assert len(page["items"]) == 2


def test_collection_csv_export(
    client: TestClient, sample_card_payload: dict[str, Any]
) -> None:
    _create_card(client, sample_card_payload, favorite=True)
    response = client.get("/api/cards/export.csv")
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    text = response.text
    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    assert "player_name" in (reader.fieldnames or [])
    assert len(rows) == 1
    assert "api_key" not in text.lower()
    assert "authorization" not in text.lower()


def test_csv_export_respects_filter(
    client: TestClient, sample_card_payload: dict[str, Any]
) -> None:
    _create_card(client, sample_card_payload, favorite=True, card_number="E1")
    _create_card(client, sample_card_payload, favorite=False, card_number="E2")
    response = client.get("/api/cards/export.csv", params={"favorite": True})
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert len(rows) == 1
    assert rows[0]["favorite"] in {"True", "true", "1"}


def test_empty_export_has_headers(client: TestClient) -> None:
    response = client.get("/api/cards/export.csv")
    assert response.status_code == 200
    lines = response.text.strip().splitlines()
    assert len(lines) >= 1
    assert "player_name" in lines[0]


def test_export_creates_outbound_run(
    client: TestClient, sample_card_payload: dict[str, Any]
) -> None:
    _create_card(client, sample_card_payload)
    client.get("/api/cards/export.csv")
    listing = client.get(
        "/api/integrations/runs",
        params={"integration_type": "collection_export", "direction": "outbound"},
    ).json()
    assert listing["total"] >= 1
    assert listing["items"][0]["integration_name"] == "Collection CSV Export"
