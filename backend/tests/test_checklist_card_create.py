"""Checklist-aware card creation and repair tests."""

from __future__ import annotations

from typing import Any, Optional

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.card import Sport
from app.models.card_set import CardSet
from app.models.catalog import CatalogCard, CatalogSet
from app.models.checklist_link import CardChecklistLink
from app.services.checklist_classification import apply_classification, classify_checklist_group


def _create_set_collection(client: TestClient, *, name: str = "NBA Hoops") -> dict[str, Any]:
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    return client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent["id"],
            "provider": "cardsight",
            "provider_release_id": f"rel-{name.lower().replace(' ', '-')}",
            "display_name": name,
            "year": "2025-26",
            "manufacturer": "Topps",
            "sport": "Basketball",
            "brand": "Hoops",
            "expected_card_count": 971,
        },
    ).json()


def _seed_brunson_checklist(db_session: Session, card_set_id: str) -> list[CatalogCard]:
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
    rows = [
        {
            "card_number": "190",
            "player_name": "Jalen Brunson",
            "team": "New York Knicks",
            "subset": "Base Set",
            "source_record_id": "src-190",
        },
        {
            "card_number": "278",
            "player_name": "Jalen Brunson",
            "team": "New York Knicks",
            "subset": "Base - All-Stars",
            "source_record_id": "src-278",
        },
        {
            "card_number": "PA-13",
            "player_name": "Jalen Brunson",
            "team": "New York Knicks",
            "subset": "Pay Attention",
            "source_record_id": "src-pa13",
        },
        {
            "card_number": "H-9",
            "player_name": "Jalen Brunson",
            "team": "New York Knicks",
            "subset": "Hoopers",
            "source_record_id": "src-h9",
        },
        {
            "card_number": "BO-7",
            "player_name": "Jalen Brunson",
            "team": "New York Knicks",
            "subset": "Boom Shaka Laka",
            "source_record_id": "src-bo7",
        },
        {
            "card_number": "50",
            "player_name": "Other Player",
            "team": "BOS",
            "subset": "Base Set",
            "source_record_id": "src-50",
        },
    ]
    created: list[CatalogCard] = []
    for row in rows:
        card = CatalogCard(
            catalog_set_id=catalog_set.id,
            sport=Sport.BASKETBALL,
            season="2025-26",
            manufacturer="Topps",
            product_name="NBA Hoops",
            card_number=row["card_number"],
            player_name=row["player_name"],
            team=row.get("team"),
            subset=row["subset"],
            parallel="",
            variation="",
            source_record_id=row["source_record_id"],
        )
        apply_classification(card)
        db_session.add(card)
        created.append(card)
    card_set = db_session.get(CardSet, card_set_id)
    assert card_set is not None
    card_set.catalog_set_id = catalog_set.id
    card_set.checklist_card_count = len(rows)
    db_session.commit()
    for card in created:
        db_session.refresh(card)
    return created


def test_base_all_stars_group_is_base() -> None:
    assert classify_checklist_group(subset="Base - All-Stars", parallel="") == "base"


def test_search_keeps_brunson_variants_separate(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    _seed_brunson_checklist(db_session, created["card_set"]["id"])
    response = client.get(
        f"/api/card-sets/{created['card_set']['id']}/cards/search",
        params={"player": "Jalen Brunson", "limit": 20},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["count"] >= 5
    numbers = {item["card_number"] for item in body["results"]}
    assert {"190", "278", "PA-13", "H-9", "BO-7"}.issubset(numbers)
    all_stars = next(item for item in body["results"] if item["card_number"] == "278")
    assert all_stars["subset"] == "Base - All-Stars"
    assert all_stars["checklist_group"] == "base"
    assert all_stars["checklist_entry_id"]


def test_create_preserves_subset_and_link(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    rows = _seed_brunson_checklist(db_session, created["card_set"]["id"])
    entry = next(row for row in rows if row.card_number == "278")
    assert entry.checklist_group == "base"

    before = client.get(f"/api/collections/{created['id']}/progress").json()
    assert before["groups"]["base"]["owned"] == 0

    response = client.post(
        "/api/cards",
        json={
            "sport": "basketball",
            "player_name": "Jalen Brunson",
            "year": 2025,
            "manufacturer": "Topps",
            "set_name": "NBA Hoops",
            "card_number": "278",
            "team": "New York Knicks",
            "subset": "Base - All-Stars",
            "collection_id": created["id"],
            "checklist_entry_id": entry.id,
            "condition": "near_mint",
            "quantity": 1,
        },
    )
    assert response.status_code == 201, response.text
    card = response.json()
    assert card["subset"] == "Base - All-Stars"
    assert card["card_number"] == "278"

    link = db_session.scalars(
        select(CardChecklistLink).where(CardChecklistLink.card_id == card["id"])
    ).first()
    assert link is not None
    assert link.catalog_card_id == entry.id

    progress = client.get(f"/api/collections/{created['id']}/progress").json()
    assert progress["groups"]["base"]["owned"] == before["groups"]["base"]["owned"] + 1
    assert progress["groups"]["insert"]["owned"] == 0

    checklist = client.get(
        f"/api/collections/{created['id']}/checklist",
        params={"subset": "Base - All-Stars", "status": "all"},
    ).json()
    assert any(item["card_number"] == "278" and item["owned"] for item in checklist["items"])


def test_player_only_suggest_not_allowed(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    _seed_brunson_checklist(db_session, created["card_set"]["id"])
    response = client.get(
        f"/api/collections/{created['id']}/checklist/suggest",
        params={"card_number": "x", "player_name": "Jalen Brunson"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"none", "unavailable"}
    assert body["match"] is None


def test_unique_number_repairs_unlinked_card(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    rows = _seed_brunson_checklist(db_session, created["card_set"]["id"])
    entry = next(row for row in rows if row.card_number == "50")

    owned = client.post(
        "/api/cards",
        json={
            "sport": "basketball",
            "player_name": "Other Player",
            "year": 2025,
            "manufacturer": "Topps",
            "set_name": "NBA Hoops",
            "card_number": "50",
            "team": "BOS",
            "collection_id": created["id"],
        },
    ).json()
    assert (
        db_session.scalars(
            select(CardChecklistLink).where(CardChecklistLink.card_id == owned["id"])
        ).first()
        is None
    )

    repaired = client.post(
        f"/api/cards/{owned['id']}/checklist-match",
        params={"auto": True},
    ).json()
    assert repaired["repaired"] is True
    assert repaired["status"] == "linked"
    assert repaired["match"]["checklist_entry_id"] == entry.id
    assert repaired["match"]["subset"] == "Base Set"

    owned_after = client.get(f"/api/cards/{owned['id']}").json()
    assert owned_after["subset"] == "Base Set"


def test_ambiguous_number_requires_review(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    # Two rows sharing the same number with different subsets.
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
    for subset, source in (("Base Set", "a"), ("Base - All-Stars", "b")):
        card = CatalogCard(
            catalog_set_id=catalog_set.id,
            sport=Sport.BASKETBALL,
            season="2025-26",
            manufacturer="Topps",
            product_name="NBA Hoops",
            card_number="278",
            player_name="Jalen Brunson",
            team="New York Knicks",
            subset=subset,
            parallel="",
            variation="",
            source_record_id=source,
        )
        apply_classification(card)
        db_session.add(card)
    card_set = db_session.get(CardSet, created["card_set"]["id"])
    assert card_set is not None
    card_set.catalog_set_id = catalog_set.id
    card_set.checklist_card_count = 2
    db_session.commit()

    owned = client.post(
        "/api/cards",
        json={
            "sport": "basketball",
            "player_name": "Jalen Brunson",
            "year": 2025,
            "manufacturer": "Topps",
            "set_name": "NBA Hoops",
            "card_number": "278",
            "collection_id": created["id"],
        },
    ).json()
    suggestion = client.get(f"/api/cards/{owned['id']}/checklist-match").json()
    assert suggestion["status"] == "ambiguous"
    assert len(suggestion["candidates"]) == 2
    repaired = client.post(
        f"/api/cards/{owned['id']}/checklist-match",
        params={"auto": True},
    ).json()
    assert repaired["repaired"] is False
    assert repaired["status"] == "ambiguous"
