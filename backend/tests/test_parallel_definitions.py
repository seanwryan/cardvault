"""Parallel definition parsing and import tests."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from app.services.parallel_definition_parse import parse_parallel_line, parse_parallel_list


SAMPLE_LIST = """
Hobby/Jumbo Parallels:
Rainbow
Pixel Burst
Rainbow Yellow - /275
Rainbow Green & Blue - /249 (1:35 Hobby; 1:9 Jumbo)
Pixel Burst Gold - /50
Pixel Burst Platinum - 1/1

Retail Parallels:
Green Hoops (Blaster exclusive)
Rainbow Blue & Yellow - /275
Light Burst Platinum 1/1
"""


def test_parse_serial_and_one_of_one() -> None:
    yellow = parse_parallel_line("Rainbow Yellow - /275", sort_order=0)
    assert yellow is not None
    assert yellow.name == "Rainbow Yellow"
    assert yellow.serial_limit == 275
    assert yellow.one_of_one is False

    platinum = parse_parallel_line("Pixel Burst Platinum - 1/1", sort_order=1)
    assert platinum is not None
    assert platinum.name == "Pixel Burst Platinum"
    assert platinum.serial_limit == 1
    assert platinum.one_of_one is True

    plain = parse_parallel_line("Rainbow (Hobby – 1:3; Jumbo – 1:2)", sort_order=2)
    assert plain is not None
    assert plain.name == "Rainbow"
    assert plain.serial_limit is None


def test_parse_list_preserves_order_and_skips_headers() -> None:
    items = parse_parallel_list(SAMPLE_LIST)
    names = [item.name for item in items]
    assert names[0] == "Rainbow"
    assert "Rainbow Yellow" in names
    assert "Green Hoops" in names
    assert "Pixel Burst Platinum" in names
    assert "Hobby/Jumbo Parallels" not in names
    assert "Retail Parallels" not in names
    yellow = next(item for item in items if item.name == "Rainbow Yellow")
    assert yellow.serial_limit == 275
    assert yellow.sort_order == names.index("Rainbow Yellow")
    # Order is stable from paste order.
    assert names.index("Rainbow Yellow") < names.index("Green Hoops")


def test_import_parallel_definitions_api(client: TestClient) -> None:
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    response = client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent["id"],
            "provider": "cardsight",
            "provider_release_id": "rel-parallels-test",
            "display_name": "2025-26 Topps NBA Hoops",
            "year": "2025-26",
            "manufacturer": "Topps",
            "sport": "Basketball",
        },
    )
    assert response.status_code == 201, response.text
    created = response.json()
    card_set_id = created["card_set"]["id"]

    preview = client.post(
        f"/api/card-sets/{card_set_id}/parallel-definitions/preview",
        json={"text": SAMPLE_LIST},
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["count"] >= 8

    imported = client.post(
        f"/api/card-sets/{card_set_id}/parallel-definitions/import",
        json={"text": SAMPLE_LIST, "replace": True},
    )
    assert imported.status_code == 200, imported.text
    body = imported.json()
    assert body["imported_count"] == body["created_count"]
    assert body["imported_count"] >= 8
    names = [item["name"] for item in body["items"]]
    assert names == sorted(names, key=lambda n: names.index(n))
    jam = next(item for item in body["items"] if item["name"] == "Rainbow Yellow")
    assert jam["serial_limit"] == 275
    assert jam["sort_order"] == names.index("Rainbow Yellow")

    listed = client.get(f"/api/card-sets/{card_set_id}/parallel-definitions")
    assert listed.status_code == 200
    assert listed.json()["count"] == body["imported_count"]

    # Replace import keeps order and does not duplicate.
    again = client.post(
        f"/api/card-sets/{card_set_id}/parallel-definitions/import",
        json={"text": SAMPLE_LIST, "replace": True},
    )
    assert again.status_code == 200
    assert again.json()["imported_count"] == body["imported_count"]


def test_parallel_variant_counts_as_one_checklist_entry(
    client: TestClient, db_session
) -> None:
    from sqlalchemy.orm import Session

    from app.models.card import Sport
    from app.models.card_set import CardSet
    from app.models.catalog import CatalogCard, CatalogSet
    from app.services.checklist_classification import apply_classification

    assert isinstance(db_session, Session)
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    response = client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent["id"],
            "provider": "cardsight",
            "provider_release_id": "rel-parallel-match",
            "display_name": "NBA Hoops",
            "year": "2025-26",
            "manufacturer": "Topps",
            "sport": "Basketball",
        },
    )
    assert response.status_code == 201, response.text
    created = response.json()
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
    row = CatalogCard(
        catalog_set_id=catalog_set.id,
        sport=Sport.BASKETBALL,
        season="2025-26",
        manufacturer="Topps",
        product_name="NBA Hoops",
        card_number="13",
        player_name="Ace Bailey",
        team="Utah Jazz",
        subset="Jam Packed",
        parallel="",
    )
    apply_classification(row)
    db_session.add(row)
    card_set = db_session.get(CardSet, created["card_set"]["id"])
    assert card_set is not None
    card_set.catalog_set_id = catalog_set.id
    card_set.checklist_card_count = 1
    db_session.commit()

    owned = client.post(
        "/api/cards",
        json={
            "sport": "basketball",
            "player_name": "Ace Bailey",
            "year": 2025,
            "manufacturer": "Topps",
            "set_name": "NBA Hoops",
            "card_number": "13",
            "team": "Utah Jazz",
            "subset": "Jam Packed",
            "parallel": "Rainbow Yellow",
            "serial_number": 191,
            "serial_total": 275,
            "quantity": 1,
            "collection_id": created["id"],
        },
    )
    assert owned.status_code == 201, owned.text

    progress = client.get(f"/api/collections/{created['id']}/progress").json()
    assert progress["unique_owned_count"] == 1
    assert progress["missing_count"] == 0
    assert progress["full_release"]["owned"] == 1
