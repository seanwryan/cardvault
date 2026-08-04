"""Collection progress, checklist matching, and classification tests."""

from __future__ import annotations

from typing import Any, Optional
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.card import Sport
from app.models.card_set import CardSet
from app.models.catalog import CatalogCard, CatalogSet
from app.services.checklist_classification import (
    apply_classification,
    classify_checklist_group,
)


def _create_set_collection(
    client: TestClient,
    *,
    name: str = "NBA Hoops",
    expected_card_count: int = 971,
) -> dict[str, Any]:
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
            "expected_card_count": expected_card_count,
        },
    ).json()


def _seed_checklist(
    db_session: Session,
    card_set_id: str,
    rows: list[dict[str, Any]],
) -> CatalogSet:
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
            subset=row.get("subset", "Base Set"),
            subset_name=row.get("subset_name", row.get("subset", "Base Set")),
            parallel=row.get("parallel", ""),
            variation=row.get("variation", ""),
            source_record_id=row.get("source_record_id"),
            source_row=row.get("source_row"),
            checklist_group=row.get("checklist_group"),
        )
        apply_classification(card)
        if row.get("checklist_group"):
            card.checklist_group = row["checklist_group"]
        db_session.add(card)
    card_set = db_session.get(CardSet, card_set_id)
    assert card_set is not None
    card_set.catalog_set_id = catalog_set.id
    card_set.checklist_card_count = len(rows)
    db_session.commit()
    return catalog_set


def _add_owned(
    client: TestClient,
    collection_id: str,
    *,
    player_name: str,
    card_number: str,
    subset: str = "Base Set",
    parallel: Optional[str] = None,
    quantity: int = 1,
    catalog_provider: Optional[str] = None,
    catalog_card_id: Optional[str] = None,
    team: str = "NYK",
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "sport": "basketball",
        "player_name": player_name,
        "year": 2025,
        "manufacturer": "Topps",
        "set_name": "NBA Hoops",
        "card_number": card_number,
        "team": team,
        "subset": subset,
        "parallel": parallel,
        "quantity": quantity,
        "collection_id": collection_id,
    }
    if catalog_provider:
        payload["catalog_provider"] = catalog_provider
    if catalog_card_id:
        payload["catalog_card_id"] = catalog_card_id
    response = client.post("/api/cards", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_classify_base_insert_parallel() -> None:
    assert classify_checklist_group(subset="", parallel="") == "base"
    assert classify_checklist_group(subset="Base Set", parallel="") == "base"
    assert classify_checklist_group(subset="Kaboom", parallel="") == "insert"
    assert classify_checklist_group(subset="Base Set", parallel="Silver") == "parallel"
    assert classify_checklist_group(subset="", parallel="Gold") == "parallel"


def test_progress_null_without_checklist(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    _add_owned(
        client,
        created["id"],
        player_name="A",
        card_number="1",
        quantity=2,
    )
    response = client.get(f"/api/collections/{created['id']}/progress")
    assert response.status_code == 200
    body = response.json()
    assert body["checklist_imported"] is False
    assert body["completion_percentage"] is None
    assert body["collection_stats_only"] is True
    assert body["unique_owned_count"] == 1
    assert body["duplicate_copy_count"] == 1
    # expected_card_count alone must not invent completion
    assert body["checklist_card_count"] == 0


def test_exact_provider_match_counts(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    _seed_checklist(
        db_session,
        created["card_set"]["id"],
        [
            {
                "card_number": "148",
                "player_name": "Mitchell Robinson",
                "source_record_id": "cs-148",
                "subset": "Base Set",
            },
            {
                "card_number": "1",
                "player_name": "Other",
                "source_record_id": "cs-1",
                "subset": "Base Set",
            },
        ],
    )
    _add_owned(
        client,
        created["id"],
        player_name="Wrong Name",
        card_number="999",
        catalog_provider="cardsight",
        catalog_card_id="cs-148",
    )
    progress = client.get(f"/api/collections/{created['id']}/progress").json()
    assert progress["unique_owned_count"] == 1
    assert progress["groups"]["base"]["owned"] == 1
    assert progress["groups"]["base"]["total"] == 2
    assert progress["missing_count"] == 1


def test_exact_number_match_and_player_only_rejected(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    _seed_checklist(
        db_session,
        created["card_set"]["id"],
        [
            {
                "card_number": "10",
                "player_name": "Player A",
                "subset": "Base Set",
            },
            {
                "card_number": "20",
                "player_name": "Player B",
                "subset": "Base Set",
            },
        ],
    )
    _add_owned(
        client,
        created["id"],
        player_name="Totally Different",
        card_number="10",
        subset="Base Set",
    )
    # Player-only owned card must not match anything.
    _add_owned(
        client,
        created["id"],
        player_name="Player B",
        card_number="999",
        subset="Insert X",
        parallel="Gold",
    )
    progress = client.get(f"/api/collections/{created['id']}/progress").json()
    assert progress["unique_owned_count"] == 1
    assert progress["unmatched_owned_count"] == 1
    assert progress["groups"]["base"]["owned"] == 1


def test_ambiguous_does_not_count_until_manual_link(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    _seed_checklist(
        db_session,
        created["card_set"]["id"],
        [
            {
                "card_number": "5",
                "player_name": "Same Number A",
                "subset": "Base Set",
                "source_record_id": "a",
            },
            {
                "card_number": "5",
                "player_name": "Same Number B",
                "subset": "Kaboom",
                "source_record_id": "b",
            },
        ],
    )
    owned = _add_owned(
        client,
        created["id"],
        player_name="Mystery",
        card_number="5",
        subset="",
        parallel=None,
    )
    progress = client.get(f"/api/collections/{created['id']}/progress").json()
    assert progress["unique_owned_count"] == 0
    assert progress["ambiguous_owned_count"] == 1

    checklist = client.get(f"/api/collections/{created['id']}/checklist").json()
    target = next(i for i in checklist["items"] if i["player_name"] == "Same Number A")
    linked = client.post(
        f"/api/collections/{created['id']}/checklist/{target['id']}/link",
        json={"owned_card_id": owned["id"]},
    )
    assert linked.status_code == 200
    body = linked.json()
    assert body["unique_owned_count"] == 1
    assert body["ambiguous_owned_count"] == 0

    unlinked = client.delete(
        f"/api/collections/{created['id']}/checklist/{target['id']}/link/{owned['id']}"
    )
    assert unlinked.status_code == 200
    assert unlinked.json()["unique_owned_count"] == 0
    assert unlinked.json()["ambiguous_owned_count"] == 1


def test_duplicates_count_as_one_unique(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    _seed_checklist(
        db_session,
        created["card_set"]["id"],
        [
            {
                "card_number": "7",
                "player_name": "Star",
                "subset": "Base Set",
                "source_record_id": "star-7",
            }
        ],
    )
    _add_owned(
        client,
        created["id"],
        player_name="Star",
        card_number="7",
        quantity=3,
        catalog_provider="cardsight",
        catalog_card_id="star-7",
    )
    progress = client.get(f"/api/collections/{created['id']}/progress").json()
    assert progress["unique_owned_count"] == 1
    assert progress["total_owned_copies"] == 3
    assert progress["duplicate_copy_count"] == 2


def test_base_and_full_release_differ(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    _seed_checklist(
        db_session,
        created["card_set"]["id"],
        [
            {"card_number": "1", "player_name": "Base", "subset": "Base Set"},
            {"card_number": "2", "player_name": "Insert", "subset": "Kaboom"},
            {
                "card_number": "1",
                "player_name": "Base",
                "subset": "Base Set",
                "parallel": "Silver",
            },
        ],
    )
    _add_owned(
        client,
        created["id"],
        player_name="Base",
        card_number="1",
        subset="Base Set",
    )
    progress = client.get(f"/api/collections/{created['id']}/progress").json()
    assert progress["groups"]["base"]["total"] == 1
    assert progress["groups"]["insert"]["total"] == 1
    assert progress["groups"]["parallel"]["total"] == 1
    assert progress["groups"]["base"]["owned"] == 1
    assert progress["groups"]["insert"]["owned"] == 0
    assert progress["full_release"]["total"] == 3
    assert progress["full_release"]["owned"] == 1
    assert progress["groups"]["base"]["percentage"] == 100.0
    assert progress["full_release"]["percentage"] == 33.3
    subset_names = {item["name"] for item in progress["subsets"]}
    assert "Base Set" in subset_names
    assert "Kaboom" in subset_names


def test_missing_list_excludes_owned(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    _seed_checklist(
        db_session,
        created["card_set"]["id"],
        [
            {"card_number": "1", "player_name": "Owned", "subset": "Base Set"},
            {"card_number": "2", "player_name": "Missing", "subset": "Base Set"},
        ],
    )
    _add_owned(
        client,
        created["id"],
        player_name="Owned",
        card_number="1",
        subset="Base Set",
    )
    missing = client.get(
        f"/api/collections/{created['id']}/checklist",
        params={"status": "missing"},
    ).json()
    assert missing["total"] == 1
    assert missing["items"][0]["player_name"] == "Missing"
    assert missing["items"][0]["owned"] is False


def test_nested_same_set_counts_unrelated_does_not(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    _seed_checklist(
        db_session,
        created["card_set"]["id"],
        [{"card_number": "3", "player_name": "Nested", "subset": "Base Set"}],
    )
    # Manual nested folder under the set
    child = client.post(
        "/api/collections",
        json={"name": "Binder page", "parent_id": created["id"]},
    ).json()
    _add_owned(
        client,
        child["id"],
        player_name="Nested",
        card_number="3",
        subset="Base Set",
    )
    # Sibling under Basketball parent — not counted
    sibling = client.post(
        "/api/collections",
        json={"name": "Other folder", "parent_id": created["parent_id"]},
    ).json()
    _add_owned(
        client,
        sibling["id"],
        player_name="Nested",
        card_number="3",
        subset="Base Set",
    )
    progress = client.get(f"/api/collections/{created['id']}/progress").json()
    assert progress["unique_owned_count"] == 1
    assert progress["total_owned_copies"] == 1


def test_progress_makes_zero_external_http(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    created = _create_set_collection(client)
    _seed_checklist(
        db_session,
        created["card_set"]["id"],
        [{"card_number": "1", "player_name": "A", "subset": "Base Set"}],
    )
    _add_owned(client, created["id"], player_name="A", card_number="1")

    calls = {"n": 0}

    class Boom(httpx.Client):
        def __init__(self, *a: Any, **k: Any) -> None:
            calls["n"] += 1
            raise RuntimeError("external http forbidden")

    monkeypatch.setattr(httpx, "Client", Boom)
    assert client.get(f"/api/collections/{created['id']}/progress").status_code == 200
    assert (
        client.get(f"/api/collections/{created['id']}/checklist").status_code == 200
    )
    assert calls["n"] == 0


def test_add_from_checklist_is_local_card_create(
    client: TestClient, db_session: Session
) -> None:
    """Adding a missing checklist card is a normal local POST /api/cards."""
    created = _create_set_collection(client)
    _seed_checklist(
        db_session,
        created["card_set"]["id"],
        [
            {
                "card_number": "88",
                "player_name": "New Add",
                "subset": "Base Set",
                "team": "BOS",
                "source_record_id": "new-88",
            }
        ],
    )
    with patch("httpx.Client") as mock_client:
        owned = _add_owned(
            client,
            created["id"],
            player_name="New Add",
            card_number="88",
            subset="Base Set",
            team="BOS",
            catalog_provider="cardsight",
            catalog_card_id="new-88",
        )
        assert owned["player_name"] == "New Add"
        mock_client.assert_not_called()
    progress = client.get(f"/api/collections/{created['id']}/progress").json()
    assert progress["unique_owned_count"] == 1
    assert progress["missing_count"] == 0


def test_progress_overview_tracks_imported_only(
    client: TestClient, db_session: Session
) -> None:
    with_checklist = _create_set_collection(client, name="Tracked Set")
    _seed_checklist(
        db_session,
        with_checklist["card_set"]["id"],
        [{"card_number": "1", "player_name": "A", "subset": "Base Set"}],
    )
    _create_set_collection(client, name="No Checklist Yet")
    overview = client.get("/api/collections/progress-overview").json()
    assert len(overview["tracked_sets"]) == 1
    assert overview["tracked_sets"][0]["collection_id"] == with_checklist["id"]
    assert overview["total_missing_across_tracked"] == 1


def test_progress_returns_all_subsets_including_zero_owned_inserts(
    client: TestClient, db_session: Session
) -> None:
    created = _create_set_collection(client)
    _seed_checklist(
        db_session,
        created["card_set"]["id"],
        [
            {
                "card_number": "1",
                "player_name": "Base A",
                "subset": "Base Set",
                "checklist_group": "base",
                "source_row": 10,
            },
            {
                "card_number": "2",
                "player_name": "Base B",
                "subset": "Base Set",
                "checklist_group": "base",
                "source_row": 11,
            },
            {
                "card_number": "AS-1",
                "player_name": "Star",
                "subset": "Base - All-Stars",
                "checklist_group": "base",
                "source_row": 20,
            },
            {
                "card_number": "JP-13",
                "player_name": "Ace Bailey",
                "subset": "Jam Packed",
                "checklist_group": "insert",
                "source_row": 100,
            },
            {
                "card_number": "JP-1",
                "player_name": "LeBron James",
                "subset": "Jam Packed",
                "checklist_group": "insert",
                "source_row": 101,
            },
            {
                "card_number": "BSL-1",
                "player_name": "Later Insert",
                "subset": "Boom Shaka Laka",
                "checklist_group": "insert",
                "source_row": 200,
            },
        ],
    )
    _add_owned(
        client,
        created["id"],
        player_name="Star",
        card_number="AS-1",
        subset="Base - All-Stars",
    )
    progress = client.get(f"/api/collections/{created['id']}/progress").json()
    subsets = progress["subsets"]
    names = [item["name"] for item in subsets]
    assert names == [
        "Base Set",
        "Base - All-Stars",
        "Jam Packed",
        "Boom Shaka Laka",
    ]
    assert len(subsets) == 4
    jam = next(item for item in subsets if item["name"] == "Jam Packed")
    assert jam["total"] == 2
    assert jam["owned"] == 0
    assert jam["checklist_group"] == "insert"
    assert jam["sort_order"] == 2
    boom = next(item for item in subsets if item["name"] == "Boom Shaka Laka")
    assert boom["owned"] == 0
    assert boom["checklist_group"] == "insert"
    all_stars = next(item for item in subsets if item["name"] == "Base - All-Stars")
    assert all_stars["owned"] == 1
    assert all_stars["total"] == 1


def test_synthetic_progress_includes_all_27_sections_and_jam_packed(
    client: TestClient, monkeypatch
) -> None:
    from pathlib import Path

    fixture = (
        Path(__file__).resolve().parent
        / "fixtures"
        / "synthetic_demo_basketball_checklist.xlsx"
    )
    created = _create_set_collection(client, expected_card_count=1040)
    card_set_id = created["card_set"]["id"]

    class Boom(httpx.Client):
        def __init__(self, *a: Any, **k: Any) -> None:
            raise RuntimeError("external http forbidden")

    monkeypatch.setattr(httpx, "Client", Boom)

    preview = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/preview",
        files={
            "file": (
                fixture.name,
                fixture.read_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    imported = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/import",
        json={
            "import_token": body["import_token"],
            "smart_import": True,
            "import_mode": "replace",
            "duplicate_behavior": "skip",
            "accept_metadata": {"expected_card_count": True},
        },
    )
    assert imported.status_code == 200, imported.text
    assert imported.json()["checklist_card_count"] == 1040

    progress = client.get(f"/api/collections/{created['id']}/progress").json()
    subsets = progress["subsets"]
    assert len(subsets) == 27
    assert progress["full_release"]["total"] == 1040
    names = [item["name"] for item in subsets]
    assert "Jam Packed" in names
    assert names[0] == "Base Set"
    assert names[-1] == "Boom Shaka Laka"
    jam = next(item for item in subsets if item["name"] == "Jam Packed")
    assert jam["total"] == 15
    assert jam["owned"] == 0
    assert jam["checklist_group"] == "insert"
    assert jam["sort_order"] == names.index("Jam Packed")
    assert sum(1 for item in subsets if item["checklist_group"] == "insert") >= 20
    assert [item["sort_order"] for item in subsets] == list(range(27))
