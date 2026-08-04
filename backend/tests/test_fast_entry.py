"""Fast Add / checklist-first entry tests (local-only)."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.card import Sport
from app.models.card_set import CardSet
from app.models.catalog import CatalogCard, CatalogSet
from app.models.checklist_link import CardChecklistLink
from app.services.checklist_classification import apply_classification


def _create_set_collection(client: TestClient, *, name: str = "NBA Hoops") -> dict[str, Any]:
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    return client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent["id"],
            "provider": "cardsight",
            "provider_release_id": f"rel-{name.lower().replace(' ', '-')}-fast",
            "display_name": name,
            "year": "2025-26",
            "manufacturer": "Topps",
            "sport": "Basketball",
            "brand": "Hoops",
            "expected_card_count": 971,
        },
    ).json()


def _seed_checklist(db_session: Session, card_set_id: str) -> list[CatalogCard]:
    catalog_set = CatalogSet(
        sport=Sport.BASKETBALL,
        season="2025-26",
        year=2025,
        manufacturer="Topps",
        product_name="NBA Hoops",
        release_name="NBA Hoops",
        source_name="test",
    )
    db_session.add(catalog_set)
    db_session.flush()
    specs = [
        ("190", "Jalen Brunson", "New York Knicks", "Base Set", "src-190"),
        ("278", "Jalen Brunson", "New York Knicks", "Base - All-Stars", "src-278"),
        ("H-9", "Jalen Brunson", "New York Knicks", "Hoopers", "src-h9-jb"),
        ("H-9", "Another Player", "BOS", "Another subset", "src-h9-ap"),
        ("PA-13", "Jalen Brunson", "New York Knicks", "Pay Attention", "src-pa13"),
        ("HRS-AB", "Ace Bailey", "UTA", "Hot Rookies", "src-hrs"),
    ]
    rows: list[CatalogCard] = []
    for number, player, team, subset, source in specs:
        row = CatalogCard(
            catalog_set_id=catalog_set.id,
            sport=Sport.BASKETBALL,
            season="2025-26",
            manufacturer="Topps",
            product_name="NBA Hoops",
            card_number=number,
            player_name=player,
            team=team,
            subset=subset,
            parallel="",
            variation="",
            source_record_id=source,
        )
        apply_classification(row)
        db_session.add(row)
        rows.append(row)
    card_set = db_session.get(CardSet, card_set_id)
    assert card_set is not None
    card_set.catalog_set_id = catalog_set.id
    card_set.checklist_card_count = len(specs)
    db_session.commit()
    for row in rows:
        db_session.refresh(row)
    return rows


def test_exact_unique_number_adds_atomically(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    rows = _seed_checklist(db_session, created["card_set"]["id"])
    entry = next(row for row in rows if row.card_number == "278")

    with patch("httpx.Client") as mock_http:
        search = client.get(
            f"/api/collections/{created['id']}/fast-entry/search",
            params={"q": "278"},
        ).json()
        assert search["exact_match"] is True
        assert search["ambiguous"] is False
        assert search["results"][0]["checklist_entry_id"] == entry.id
        assert search["results"][0]["subset"] == "Base - All-Stars"
        assert search["results"][0]["checklist_group"] == "base"

        added = client.post(
            f"/api/collections/{created['id']}/fast-entry",
            json={"checklist_entry_id": entry.id},
        )
        assert added.status_code == 200, added.text
        body = added.json()
        assert body["action"] == "created"
        assert body["subset"] == "Base - All-Stars"
        assert body["confirmation"].startswith("Added #278")
        mock_http.assert_not_called()

    link = db_session.scalars(
        select(CardChecklistLink).where(CardChecklistLink.card_id == body["card_id"])
    ).first()
    assert link is not None
    assert link.catalog_card_id == entry.id

    progress = client.get(f"/api/collections/{created['id']}/progress").json()
    assert progress["groups"]["base"]["owned"] >= 1
    assert progress["groups"]["insert"]["owned"] == 0


def test_alphanumeric_case_insensitive(client: TestClient, db_session: Session) -> None:
    created = _create_set_collection(client)
    rows = _seed_checklist(db_session, created["card_set"]["id"])
    entry = next(row for row in rows if row.card_number == "HRS-AB")
    search = client.get(
        f"/api/collections/{created['id']}/fast-entry/search",
        params={"q": "hrs-ab"},
    ).json()
    assert search["exact_match"] is True
    assert search["results"][0]["checklist_entry_id"] == entry.id


def test_ambiguous_number_does_not_auto_add(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    _seed_checklist(db_session, created["card_set"]["id"])
    search = client.get(
        f"/api/collections/{created['id']}/fast-entry/search",
        params={"q": "H-9"},
    ).json()
    assert search["exact_match"] is False
    assert search["ambiguous"] is True
    assert len([r for r in search["results"] if r["match_kind"] == "exact_number"]) == 2


def test_player_search_keeps_variants(client: TestClient, db_session: Session) -> None:
    created = _create_set_collection(client)
    _seed_checklist(db_session, created["card_set"]["id"])
    search = client.get(
        f"/api/collections/{created['id']}/fast-entry/search",
        params={"q": "Jalen Brunson"},
    ).json()
    numbers = {item["card_number"] for item in search["results"]}
    assert {"190", "278", "H-9", "PA-13"}.issubset(numbers)


def test_duplicate_increments_quantity(client: TestClient, db_session: Session) -> None:
    created = _create_set_collection(client)
    rows = _seed_checklist(db_session, created["card_set"]["id"])
    entry = next(row for row in rows if row.card_number == "190")
    first = client.post(
        f"/api/collections/{created['id']}/fast-entry",
        json={"checklist_entry_id": entry.id},
    ).json()
    second = client.post(
        f"/api/collections/{created['id']}/fast-entry",
        json={
            "checklist_entry_id": entry.id,
            "duplicate_behavior": "increment_quantity",
        },
    ).json()
    assert second["action"] == "quantity_incremented"
    assert second["card_id"] == first["card_id"]
    assert second["quantity"] == 2


def test_separate_copy_mode(client: TestClient, db_session: Session) -> None:
    created = _create_set_collection(client)
    rows = _seed_checklist(db_session, created["card_set"]["id"])
    entry = next(row for row in rows if row.card_number == "PA-13")
    first = client.post(
        f"/api/collections/{created['id']}/fast-entry",
        json={"checklist_entry_id": entry.id},
    ).json()
    second = client.post(
        f"/api/collections/{created['id']}/fast-entry",
        json={
            "checklist_entry_id": entry.id,
            "duplicate_behavior": "separate_copy",
        },
    ).json()
    assert second["action"] == "created"
    assert second["card_id"] != first["card_id"]
    assert second["quantity"] == 1


def test_rejects_foreign_checklist_entry(
    client: TestClient, db_session: Session
) -> None:
    one = _create_set_collection(client, name="Set One")
    two = _create_set_collection(client, name="Set Two")
    rows_one = _seed_checklist(db_session, one["card_set"]["id"])
    # Distinct checklist identity for set two (global uniqueness constraint).
    catalog_set = CatalogSet(
        sport=Sport.BASKETBALL,
        season="2024-25",
        year=2024,
        manufacturer="Panini",
        product_name="Other Set",
        release_name="Other Set",
        source_name="test",
    )
    db_session.add(catalog_set)
    db_session.flush()
    local = CatalogCard(
        catalog_set_id=catalog_set.id,
        sport=Sport.BASKETBALL,
        season="2024-25",
        manufacturer="Panini",
        product_name="Other Set",
        card_number="1",
        player_name="Local Only",
        team="BOS",
        subset="Base Set",
        parallel="",
        variation="",
        source_record_id="local-1",
    )
    apply_classification(local)
    db_session.add(local)
    card_set = db_session.get(CardSet, two["card_set"]["id"])
    assert card_set is not None
    card_set.catalog_set_id = catalog_set.id
    card_set.checklist_card_count = 1
    db_session.commit()

    foreign = rows_one[0]
    response = client.post(
        f"/api/collections/{two['id']}/fast-entry",
        json={"checklist_entry_id": foreign.id},
    )
    assert response.status_code == 400


def test_no_checklist_response(client: TestClient) -> None:
    created = _create_set_collection(client, name="Empty Checklist")
    search = client.get(
        f"/api/collections/{created['id']}/fast-entry/search",
        params={"q": "278"},
    ).json()
    assert search["checklist_imported"] is False
    assert "Import a checklist" in (search["message"] or "")


def test_undo_decrements_or_deletes(client: TestClient, db_session: Session) -> None:
    created = _create_set_collection(client)
    rows = _seed_checklist(db_session, created["card_set"]["id"])
    entry = next(row for row in rows if row.card_number == "190")
    first = client.post(
        f"/api/collections/{created['id']}/fast-entry",
        json={"checklist_entry_id": entry.id},
    ).json()
    second = client.post(
        f"/api/collections/{created['id']}/fast-entry",
        json={"checklist_entry_id": entry.id},
    ).json()
    undo_inc = client.post(
        f"/api/collections/{created['id']}/fast-entry/undo",
        json={"card_id": second["card_id"], "previous_quantity": 1},
    ).json()
    assert undo_inc["action"] == "quantity_decremented"
    assert undo_inc["quantity"] == 1

    undo_del = client.post(
        f"/api/collections/{created['id']}/fast-entry/undo",
        json={"card_id": first["card_id"]},
    ).json()
    assert undo_del["action"] == "deleted"
    assert client.get(f"/api/cards/{first['card_id']}").status_code == 404


def test_fast_add_zero_external_http(client: TestClient, db_session: Session) -> None:
    created = _create_set_collection(client)
    rows = _seed_checklist(db_session, created["card_set"]["id"])
    entry = next(row for row in rows if row.card_number == "278")

    class Boom(httpx.Client):
        def __init__(self, *a: Any, **k: Any) -> None:
            raise RuntimeError("external http forbidden")

    with patch("httpx.Client", Boom):
        assert (
            client.get(
                f"/api/collections/{created['id']}/fast-entry/search",
                params={"q": "278"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/collections/{created['id']}/fast-entry",
                json={"checklist_entry_id": entry.id},
            ).status_code
            == 200
        )
