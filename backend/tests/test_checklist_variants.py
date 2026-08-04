"""Tests for checklist variants, migration behavior, and variant progress."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.card import Card, Sport
from app.models.card_set import CardSet
from app.models.catalog import CatalogCard, CatalogSet
from app.models.checklist_group import ChecklistGroup
from app.models.checklist_link import CardChecklistLink
from app.models.checklist_variant import ChecklistVariant
from app.models.collection import Collection
from app.models.parallel_definition import ParallelDefinition
from app.services import checklist_groups as groups_service
from app.services import collection_progress as progress_service
from app.services import combined_import as combined_import_service
from app.services.master_list_parse import parse_master_list

FIXTURE = (
    Path(__file__).parent
    / "fixtures"
    / "synthetic_demo_master_card_list.txt"
)


def _seed_set(db: Session) -> tuple[CardSet, Collection, CatalogSet]:
    catalog = CatalogSet(
        sport=Sport.BASKETBALL,
        season="2025-26",
        manufacturer="Topps",
        product_name="NBA Hoops",
        source_name="test",
    )
    db.add(catalog)
    db.flush()
    card_set = CardSet(
        provider="local",
        canonical_name="2025-26 Topps NBA Hoops",
        display_name="2025-26 Topps NBA Hoops",
        sport="basketball",
        year="2025-26",
        manufacturer="Topps",
        brand="NBA Hoops",
        catalog_set_id=catalog.id,
    )
    db.add(card_set)
    db.flush()
    collection = Collection(
        name="Hoops",
        collection_type="set",
        card_set_id=card_set.id,
    )
    db.add(collection)
    db.flush()

    for i, (subset, cat) in enumerate(
        [
            ("Base Set", "base"),
            ("Base Set", "base"),
            ("Jam Packed", "insert"),
            ("Jam Packed", "insert"),
            ("Finals Pursuit", "insert"),
        ],
        start=1,
    ):
        number = str(i) if subset == "Base Set" else (
            f"JP-{i}" if subset == "Jam Packed" else f"FP-{i}"
        )
        db.add(
            CatalogCard(
                catalog_set_id=catalog.id,
                sport=Sport.BASKETBALL,
                season="2025-26",
                manufacturer="Topps",
                product_name="NBA Hoops",
                card_number=number,
                player_name=f"Player {i}",
                subset=subset,
                subset_name=subset,
                checklist_group=cat,
                source_row=i,
            )
        )
    db.commit()
    return card_set, collection, catalog


def test_xlsx_only_creates_standard_variants(db_session: Session):
    card_set, _, catalog = _seed_set(db_session)
    groups = groups_service.ensure_groups_for_catalog(
        db_session,
        card_set_id=card_set.id,
        catalog_set_id=catalog.id,
        create_standard=True,
    )
    db_session.commit()
    assert len(groups) >= 3
    for g in groups:
        if g.name != "Finals Pursuit":
            std = [
                v
                for v in db_session.query(ChecklistVariant)
                .filter_by(checklist_group_id=g.id)
                .all()
                if v.is_standard
            ]
            assert len(std) == 1


def test_apply_master_list_group_specific_variants(db_session: Session):
    card_set, _, catalog = _seed_set(db_session)
    text = FIXTURE.read_text(encoding="utf-8")
    result = combined_import_service.apply_master_list_to_set(
        db_session, card_set, text
    )
    assert result["applied"] is True
    jam = (
        db_session.query(ChecklistGroup)
        .filter_by(card_set_id=card_set.id, name="Jam Packed")
        .one()
    )
    names = {
        v.name
        for v in db_session.query(ChecklistVariant)
        .filter_by(checklist_group_id=jam.id)
        .all()
    }
    assert "Standard" in names
    assert "Green Hoops" in names
    assert "First Round" not in names  # Finals Pursuit only

    finals = (
        db_session.query(ChecklistGroup)
        .filter_by(card_set_id=card_set.id, name="Finals Pursuit")
        .one()
    )
    assert finals.has_standard is False
    f_names = {
        v.name
        for v in db_session.query(ChecklistVariant)
        .filter_by(checklist_group_id=finals.id)
        .all()
    }
    assert "First Round" in f_names
    assert "Standard" not in f_names or not any(
        v.is_standard
        for v in db_session.query(ChecklistVariant)
        .filter_by(checklist_group_id=finals.id)
        .all()
    )


def test_progress_counts_exact_variant_only(db_session: Session):
    card_set, collection, catalog = _seed_set(db_session)
    combined_import_service.apply_master_list_to_set(
        db_session, card_set, FIXTURE.read_text(encoding="utf-8")
    )
    base = (
        db_session.query(ChecklistGroup)
        .filter_by(card_set_id=card_set.id, name="Base Set")
        .one()
    )
    rainbow = (
        db_session.query(ChecklistVariant)
        .filter_by(checklist_group_id=base.id, name="Rainbow")
        .one()
    )
    standard = (
        db_session.query(ChecklistVariant)
        .filter_by(checklist_group_id=base.id, is_standard=True)
        .one()
    )
    entry = (
        db_session.query(CatalogCard)
        .filter_by(catalog_set_id=catalog.id, subset_name="Base Set")
        .first()
    )
    card = Card(
        sport=Sport.BASKETBALL,
        player_name=entry.player_name,
        year=2025,
        manufacturer="Topps",
        set_name="Hoops",
        card_number=entry.card_number,
        parallel="Rainbow",
        checklist_variant_id=rainbow.id,
        quantity=2,
        collection_id=collection.id,
    )
    db_session.add(card)
    db_session.flush()
    db_session.add(
        CardChecklistLink(
            card_id=card.id,
            catalog_card_id=entry.id,
            collection_id=collection.id,
            match_method="manual",
            is_manual=True,
        )
    )
    db_session.commit()

    progress = progress_service.compute_progress(db_session, collection.id)
    vg = {g["name"]: g for g in progress["variant_groups"]}
    base_variants = {v["name"]: v for v in vg["Base Set"]["variants"]}
    assert base_variants["Rainbow"]["owned"] == 1
    assert base_variants["Standard"]["owned"] == 0
    # Duplicate qty does not inflate unique variant progress
    assert base_variants["Rainbow"]["total"] == base_variants["Standard"]["total"]
    assert standard.id != rainbow.id


def test_entry_variants_api_is_group_specific(client: TestClient, db_session: Session):
    card_set, _, catalog = _seed_set(db_session)
    combined_import_service.apply_master_list_to_set(
        db_session, card_set, FIXTURE.read_text(encoding="utf-8")
    )
    jam_entry = (
        db_session.query(CatalogCard)
        .filter_by(catalog_set_id=catalog.id, subset_name="Jam Packed")
        .first()
    )
    base_entry = (
        db_session.query(CatalogCard)
        .filter_by(catalog_set_id=catalog.id, subset_name="Base Set")
        .first()
    )
    jam = client.get(
        f"/api/card-sets/{card_set.id}/checklist-entries/{jam_entry.id}/variants"
    ).json()
    base = client.get(
        f"/api/card-sets/{card_set.id}/checklist-entries/{base_entry.id}/variants"
    ).json()
    jam_names = {i["name"] for i in jam["items"]}
    base_names = {i["name"] for i in base["items"]}
    assert "Green Hoops" in jam_names
    assert "Green Hoops" not in base_names
    assert "Rainbow" in base_names
    assert "Rainbow" not in jam_names


def test_parallel_definitions_remain_readable_after_groups(
    client: TestClient, db_session: Session
):
    card_set, _, catalog = _seed_set(db_session)
    db_session.add(
        ParallelDefinition(
            card_set_id=card_set.id,
            name="Legacy Parallel",
            serial_limit=99,
            one_of_one=False,
            sort_order=0,
        )
    )
    db_session.commit()
    groups_service.ensure_groups_for_catalog(
        db_session,
        card_set_id=card_set.id,
        catalog_set_id=catalog.id,
    )
    db_session.commit()
    listed = client.get(f"/api/card-sets/{card_set.id}/parallel-definitions").json()
    assert any(i["name"] == "Legacy Parallel" for i in listed["items"])
