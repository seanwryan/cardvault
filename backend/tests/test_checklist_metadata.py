"""Checklist metadata inference, aliases, enrichment, and reanalysis."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.card import Sport
from app.models.card_set import CardSet
from app.models.catalog import CatalogCard, CatalogSet
from app.models.checklist_link import CardChecklistLink
from app.services.checklist_classification import apply_classification
from app.services.checklist_file_analyze import analyze_workbook
from app.services.checklist_file_columns import suggest_field_for_header
from app.services.checklist_file_parse import parse_upload
from app.services.checklist_metadata_inference import (
    infer_from_section_title,
    infer_row_metadata,
    parse_print_run,
)
from app.services.checklist_reanalysis import reanalyze_card_set_checklist

FIXTURE = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "synthetic_demo_basketball_checklist.xlsx"
)


def test_expanded_column_aliases_map_correctly() -> None:
    assert suggest_field_for_header("Card No.") == "card_number"
    assert suggest_field_for_header("Athlete") == "player_name"
    assert suggest_field_for_header("Subject") == "player_name"
    assert suggest_field_for_header("Insert Set") == "subset"
    assert suggest_field_for_header("Program") == "subset"
    assert suggest_field_for_header("RC") == "rookie_card"
    assert suggest_field_for_header("Autograph") == "autograph"
    assert suggest_field_for_header("Relic") == "memorabilia"
    assert suggest_field_for_header("Numbered To") == "print_run"
    assert suggest_field_for_header("Variant") == "variation"
    assert suggest_field_for_header("Club") == "team"


def test_explicit_rc_marker_high_confidence() -> None:
    inferred = infer_row_metadata(
        card_number="1",
        player_name="Test Player",
        column_values={"rookie_card": "RC"},
    )
    assert inferred.rookie_card is True
    assert inferred.evidence["rookie_card"].confidence == "high"
    assert inferred.evidence["rookie_card"].source == "explicit_column"


def test_reliable_rookie_section_infers_rookie() -> None:
    inferred = infer_from_section_title("Hoops Rookie Signatures")
    assert inferred.rookie_card is True
    assert inferred.autograph is True
    assert inferred.checklist_group == "insert"
    assert inferred.evidence["rookie_card"].confidence == "high"


def test_ambiguous_rookie_themed_section_does_not_overclassify() -> None:
    inferred = infer_from_section_title("Rookie Remembrance")
    assert inferred.rookie_card is not True
    assert any("rookie-themed" in w.lower() for w in inferred.warnings)


def test_autograph_and_memorabilia_sections() -> None:
    auto = infer_from_section_title("Hot Signatures")
    assert auto.autograph is True
    mem = infer_from_section_title("Rise N Shine Memorabilia")
    assert mem.memorabilia is True


def test_print_run_parsing_and_card_number_guard() -> None:
    run = parse_print_run("Red /99")
    assert run is not None
    assert run["serial_number_limit"] == 99
    assert parse_print_run("H-99") is None
    section = infer_from_section_title("Red /99")
    assert section.parallel_name == "Red"
    assert section.is_numbered is True
    assert section.serial_number_limit == 99


def test_raw_values_preserved_in_smart_analysis() -> None:
    parsed = parse_upload(FIXTURE.read_bytes(), file_name=FIXTURE.name)
    analysis = analyze_workbook(parsed)
    rows = analysis["prepared_rows"]
    assert rows
    sample = next(r for r in rows if r["card_number"] == "JP-13")
    assert sample["raw_source_values"]
    assert sample["source_section"] == "Jam Packed"
    assert sample.get("source_sheet")


def test_jam_packed_insert_not_hardcoded_as_rookie() -> None:
    """Regression: Jam Packed insert rows must not be hard-coded as rookies."""
    parsed = parse_upload(FIXTURE.read_bytes(), file_name=FIXTURE.name)
    analysis = analyze_workbook(parsed)
    row = next(
        r
        for r in analysis["prepared_rows"]
        if r["card_number"] == "JP-13" and "Casey Insert" in (r["player_name"] or "")
    )
    assert row["card_number"] == "JP-13"
    assert row["subset"] == "Jam Packed"
    assert row["source_section"] == "Jam Packed"
    assert row["checklist_group"] == "insert"
    # Workbook has no explicit RC column/marker for this row; section is not a
    # reliable all-rookie section (mixed fictional athletes).
    assert row.get("rookie_card") in (None, False)
    evidence = json.loads(row["metadata_evidence"] or "{}")
    rookie_ev = evidence.get("rookie_card")
    assert rookie_ev is None or rookie_ev.get("value") is not True


def test_hrs_ab_gets_rookie_and_autograph_from_section() -> None:
    parsed = parse_upload(FIXTURE.read_bytes(), file_name=FIXTURE.name)
    analysis = analyze_workbook(parsed)
    row = next(r for r in analysis["prepared_rows"] if r["card_number"] == "HRS-AB")
    assert row["rookie_card"] is True
    assert row["autograph"] is True
    assert "Rookie" in (row.get("display_labels") or [])
    assert "Auto" in (row.get("display_labels") or [])


def test_enrichment_sheets_do_not_duplicate_entries() -> None:
    parsed = parse_upload(FIXTURE.read_bytes(), file_name=FIXTURE.name)
    analysis = analyze_workbook(parsed)
    numbers = [r["card_number"] for r in analysis["prepared_rows"]]
    # Canonical Full Checklist should not be inflated by Base/Inserts/Teams duplicates.
    assert numbers.count("JP-13") == 1
    assert analysis["unique_row_count"] == len(analysis["prepared_rows"])


def _seed_set_with_rows(db_session: Session, client: TestClient) -> dict[str, Any]:
    parent = client.post("/api/collections", json={"name": "Basketball"}).json()
    collection = client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent["id"],
            "provider": "local",
            "provider_release_id": "rel-meta-1",
            "display_name": "NBA Hoops",
            "year": "2025-26",
            "manufacturer": "Topps",
            "sport": "Basketball",
            "brand": "Hoops",
        },
    ).json()
    card_set_id = collection["card_set"]["id"]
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
    jam = CatalogCard(
        catalog_set_id=catalog_set.id,
        sport=Sport.BASKETBALL,
        season="2025-26",
        manufacturer="Topps",
        product_name="NBA Hoops",
        card_number="JP-13",
        player_name="Casey Insert",
        team="Metro Hawks",
        subset="Jam Packed",
        parallel="",
        variation="",
        source_section="Jam Packed",
        source_sheet="Full Checklist",
        source_row=1117,
        raw_source_values=json.dumps(
            {
                "A": "JP-13",
                "B": "Casey Insert,",
                "C": "Metro Hawks",
                "section": "Jam Packed",
            }
        ),
    )
    apply_classification(jam)
    hrs = CatalogCard(
        catalog_set_id=catalog_set.id,
        sport=Sport.BASKETBALL,
        season="2025-26",
        manufacturer="Topps",
        product_name="NBA Hoops",
        card_number="HRS-AB",
        player_name="Casey Insert",
        team="Metro Hawks",
        subset="Hoops Rookie Signatures",
        parallel="",
        variation="",
        source_section="Hoops Rookie Signatures",
        source_sheet="Full Checklist",
        raw_source_values=json.dumps(
            {
                "A": "HRS-AB",
                "B": "Casey Insert,",
                "C": "Metro Hawks",
                "section": "Hoops Rookie Signatures",
            }
        ),
    )
    apply_classification(hrs)
    db_session.add_all([jam, hrs])
    card_set = db_session.get(CardSet, card_set_id)
    assert card_set is not None
    card_set.catalog_set_id = catalog_set.id
    card_set.checklist_card_count = 2
    db_session.commit()
    return {
        "collection": collection,
        "card_set_id": card_set_id,
        "jam_id": jam.id,
        "hrs_id": hrs.id,
    }


def test_reanalysis_preserves_ids_and_links(
    client: TestClient, db_session: Session
) -> None:
    seeded = _seed_set_with_rows(db_session, client)
    # Create an owned card + link to Jam Packed entry.
    create = client.post(
        "/api/cards",
        json={
            "sport": "basketball",
            "player_name": "Casey Insert",
            "year": 2025,
            "manufacturer": "Topps",
            "set_name": "NBA Hoops",
            "card_number": "JP-13",
            "collection_id": seeded["collection"]["id"],
            "checklist_entry_id": seeded["jam_id"],
        },
    )
    assert create.status_code == 201, create.text
    card_id = create.json()["id"]
    link_before = db_session.scalar(
        select(CardChecklistLink).where(CardChecklistLink.card_id == card_id)
    )
    assert link_before is not None
    old_catalog_id = link_before.catalog_card_id

    with patch("httpx.Client") as blocked:
        blocked.side_effect = RuntimeError("no external http")
        result = reanalyze_card_set_checklist(db_session, seeded["card_set_id"])

    assert result["links_broken"] == 0
    jam = db_session.get(CatalogCard, seeded["jam_id"])
    hrs = db_session.get(CatalogCard, seeded["hrs_id"])
    assert jam is not None and hrs is not None
    assert jam.id == seeded["jam_id"]
    assert jam.rookie_card is False
    assert hrs.rookie_card is True
    assert hrs.autograph is True
    link_after = db_session.scalar(
        select(CardChecklistLink).where(CardChecklistLink.card_id == card_id)
    )
    assert link_after is not None
    assert link_after.catalog_card_id == old_catalog_id


def test_fast_add_zero_external_calls_with_labels(
    client: TestClient, db_session: Session
) -> None:
    seeded = _seed_set_with_rows(db_session, client)
    reanalyze_card_set_checklist(db_session, seeded["card_set_id"])
    with patch("httpx.Client") as blocked:
        blocked.side_effect = RuntimeError("no external http")
        search = client.get(
            f"/api/collections/{seeded['collection']['id']}/fast-entry/search",
            params={"q": "HRS-AB"},
        )
    assert search.status_code == 200
    body = search.json()
    assert body["exact_match"] is True
    row = body["results"][0]
    assert row["rookie_card"] is True
    assert row["autograph"] is True
    assert "Rookie" in row["display_labels"]
    assert "Auto" in row["display_labels"]
