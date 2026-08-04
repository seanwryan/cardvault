"""Smart checklist workbook analysis tests (synthetic demo fixture)."""

from __future__ import annotations

from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from app.services import checklist_file_store as token_store
from app.services.checklist_file_analyze import (
    analyze_workbook,
    classify_row_cells,
    normalize_player_name,
    parse_metadata_from_filename,
)
from app.services.checklist_file_parse import parse_upload

FIXTURE = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "synthetic_demo_basketball_checklist.xlsx"
)


def test_filename_metadata_hints() -> None:
    """Filename parser still understands manufacturer checklist naming patterns."""
    meta = parse_metadata_from_filename(
        "2025-26-Topps-NBA-Hoops-Basketball-Checklist.xlsx"
    )
    assert meta["year"] == "2025-26"
    assert meta["manufacturer"] == "Topps"
    assert meta["brand"] == "NBA Hoops"
    assert meta["sport"] == "Basketball"


def test_synthetic_filename_sport_hint() -> None:
    meta = parse_metadata_from_filename(FIXTURE.name)
    assert meta["sport"] == "Basketball"


def test_row_classification_and_player_trim() -> None:
    assert classify_row_cells("Base Set", None, None, has_section_context=False) == "section_title"
    assert classify_row_cells("40 cards", None, None, has_section_context=True) == "count_label"
    assert (
        classify_row_cells("Base: #s 1-260", None, None, has_section_context=True)
        == "explanatory_note"
    )
    assert (
        classify_row_cells("HRS-AB", "Casey Insert,", "Metro Hawks", has_section_context=True)
        == "card_row"
    )
    assert normalize_player_name("Casey Insert,") == "Casey Insert"


def test_analyze_synthetic_fixture_selects_full_checklist() -> None:
    assert FIXTURE.exists(), f"Missing fixture {FIXTURE}"
    parsed = parse_upload(FIXTURE.read_bytes(), file_name=FIXTURE.name)
    analysis = analyze_workbook(parsed)
    assert analysis["canonical_sheet"] == "Full Checklist"
    assert "Teams" in analysis["enrichment_sheets"]
    assert analysis["canonical_sheet"] != "Teams"
    assert analysis["confidence"] == "high"
    assert analysis["requires_user_input"] is False
    assert analysis["recommended_import_strategy"] == "sectioned_sheet"
    assert analysis["counts_by_group"]["base"] == 300
    assert analysis["unique_row_count"] >= 1000
    assert analysis["skipped_note_count"] >= 3
    assert analysis["inferred_mapping"]["card_number"] == "Column A"
    assert analysis["inferred_mapping"]["player_name"] == "Column B"
    assert analysis["inferred_mapping"]["team"] == "Column C"
    assert analysis["inferred_mapping"]["subset"] == "Section title"
    prepared = analysis["prepared_rows"]
    assert any(r["card_number"] == "HRS-AB" for r in prepared)
    assert any(r["card_number"] == "BH-1" for r in prepared)
    first = next(r for r in prepared if r["card_number"] == "1")
    assert first["player_name"] == "Alex Example"
    assert not first["player_name"].endswith(",")
    assert first["checklist_group"] == "base"


def test_smart_import_api_high_confidence_no_http(
    client: TestClient, monkeypatch
) -> None:
    token_store.clear_all_for_tests()
    parent = client.post("/api/collections", json={"name": "BB"}).json()
    created = client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent["id"],
            "provider": "cardsight",
            "provider_release_id": "rel-smart-demo",
            "display_name": "Demo Basketball",
            "year": "2025-26",
            "manufacturer": "Example Brand",
            "sport": "Basketball",
            "brand": "Demo Hoops",
        },
    ).json()
    card_set_id = created["card_set"]["id"]

    calls = {"n": 0}

    class Boom(httpx.Client):
        def __init__(self, *a, **k):
            calls["n"] += 1
            raise RuntimeError("no http")

    monkeypatch.setattr(httpx, "Client", Boom)

    preview = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/preview",
        files={
            "file": (
                FIXTURE.name,
                FIXTURE.read_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    analysis = body["analysis"]
    assert analysis["confidence"] == "high"
    assert analysis["canonical_sheet"] == "Full Checklist"
    assert "prepared_rows" not in analysis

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
    result = imported.json()
    assert result["external_call_made"] is False
    assert result["checklist_card_count"] >= 1000
    assert result["cards_imported"] >= 1000
    assert calls["n"] == 0

    progress = client.get(f"/api/collections/{created['id']}/progress").json()
    assert progress["checklist_imported"] is True
    assert progress["groups"]["base"]["total"] == 300
