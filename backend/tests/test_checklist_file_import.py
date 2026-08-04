"""XLSX/CSV checklist file import tests (local-only, no CardSight)."""

from __future__ import annotations

import io
from typing import Any
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.services import checklist_file_store as token_store
from app.services.checklist_file_parse import normalize_cell_value
from app.services.checklist_classification import classify_checklist_group


def _xlsx_bytes(rows: list[list[Any]], sheet_name: str = "Base Checklist") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _create_set(client: TestClient, name: str = "NBA Hoops File") -> dict[str, Any]:
    parent = client.post("/api/collections", json={"name": "Basketball Root"}).json()
    return client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent["id"],
            "provider": "cardsight",
            "provider_release_id": f"rel-file-{name.lower().replace(' ', '-')}",
            "display_name": name,
            "year": "2025-26",
            "manufacturer": "Topps",
            "sport": "Basketball",
            "brand": "Hoops",
        },
    ).json()


def test_normalize_numeric_and_text_card_numbers() -> None:
    assert normalize_cell_value(148.0) == "148"
    assert normalize_cell_value("RC-1") == "RC-1"
    assert normalize_cell_value("0148") == "0148"
    assert normalize_cell_value("n/a") is None
    assert normalize_cell_value("-") is None


def test_classify_groups() -> None:
    assert classify_checklist_group(subset="Base Set", parallel="") == "base"
    assert classify_checklist_group(subset="Kaboom", parallel="") == "insert"
    assert classify_checklist_group(subset="Base Set", parallel="Silver") == "parallel"


def test_preview_valid_xlsx_and_csv(client: TestClient, db_session: Session) -> None:
    token_store.clear_all_for_tests()
    created = _create_set(client)
    card_set_id = created["card_set"]["id"]

    xlsx = _xlsx_bytes(
        [
            ["Title row"],
            ["Card #", "Player", "Team", "Subset", "Parallel"],
            [148.0, "Mitchell Robinson", "NYK", "Base Set", ""],
            ["RC-1", "Rookie Star", "BOS", "Kaboom", ""],
            ["1", "Base", "NYK", "Base Set", "Silver"],
        ]
    )
    response = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/preview",
        files={
            "file": (
                "2025-26 Topps NBA Hoops Checklist.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["file_type"] == "xlsx"
    assert body["import_token"]
    assert body["selected_sheet"] == "Base Checklist"
    assert body["detected_header_row"] == 1
    assert body["suggested_column_mapping"]["card_number"] == "Card #"
    assert body["suggested_column_mapping"]["player_name"] == "Player"
    assert body["external_call_made"] is False if "external_call_made" in body else True

    csv_data = (
        "Card Number,Athlete,Club,Insert Set,Variation\n"
        "10,Player A,NYK,Base Set,\n"
        "11,Player B,BOS,Inserts,\n"
    ).encode("utf-8")
    csv_resp = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/preview",
        files={"file": ("checklist.csv", csv_data, "text/csv")},
    )
    assert csv_resp.status_code == 200
    assert csv_resp.json()["file_type"] == "csv"
    assert csv_resp.json()["suggested_column_mapping"]["player_name"] == "Athlete"


def test_rejects_unsupported_and_oversized(client: TestClient) -> None:
    created = _create_set(client, name="Reject Types")
    card_set_id = created["card_set"]["id"]
    bad = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/preview",
        files={"file": ("notes.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert bad.status_code == 400

    xls = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/preview",
        files={"file": ("old.xls", b"fake", "application/vnd.ms-excel")},
    )
    assert xls.status_code == 400
    assert "xlsx" in xls.json()["detail"].lower() or "csv" in xls.json()["detail"].lower()

    with patch(
        "app.services.checklist_file_parse.get_settings"
    ) as settings_mock:
        settings = settings_mock.return_value
        settings.checklist_upload_max_bytes = 10
        settings.checklist_upload_max_rows = 50000
        settings.checklist_upload_max_columns = 100
        settings.checklist_upload_max_sheets = 30
        huge = client.post(
            f"/api/card-sets/{card_set_id}/checklist-file/preview",
            files={"file": ("big.csv", b"a" * 50, "text/csv")},
        )
    assert huge.status_code == 400


def test_replace_and_merge_modes(client: TestClient, db_session: Session) -> None:
    token_store.clear_all_for_tests()
    created = _create_set(client, name="Replace Merge")
    card_set_id = created["card_set"]["id"]
    collection_id = created["id"]

    xlsx = _xlsx_bytes(
        [
            ["Card #", "Player", "Team", "Subset", "Parallel"],
            ["1", "Alpha", "NYK", "Base Set", ""],
            ["2", "Beta", "BOS", "Kaboom", ""],
        ]
    )
    preview = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/preview",
        files={"file": ("a.xlsx", xlsx, "application/octet-stream")},
    ).json()
    mapping = preview["suggested_column_mapping"]
    imported = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/import",
        json={
            "import_token": preview["import_token"],
            "sheet_name": preview["selected_sheet"],
            "header_row": preview["detected_header_row"],
            "column_mapping": mapping,
            "import_mode": "replace",
            "duplicate_behavior": "skip",
            "accept_metadata": {"expected_card_count": True},
        },
    )
    assert imported.status_code == 200, imported.text
    body = imported.json()
    assert body["cards_imported"] == 2
    assert body["external_call_made"] is False
    assert body["provenance"]["source_type"] == "file"
    assert body["provenance"]["original_file_name"]
    assert body["checklist_card_count"] == 2

    # Progress works
    progress = client.get(f"/api/collections/{collection_id}/progress").json()
    assert progress["checklist_imported"] is True
    assert progress["checklist_card_count"] == 2

    # Merge adds a new row
    xlsx2 = _xlsx_bytes(
        [
            ["Card #", "Player", "Team", "Subset", "Parallel"],
            ["1", "Alpha", "NYK", "Base Set", ""],  # existing
            ["3", "Gamma", "CHI", "Base Set", ""],  # new
        ]
    )
    preview2 = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/preview",
        files={"file": ("b.xlsx", xlsx2, "application/octet-stream")},
    ).json()
    dry = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/import",
        json={
            "import_token": preview2["import_token"],
            "sheet_name": preview2["selected_sheet"],
            "header_row": preview2["detected_header_row"],
            "column_mapping": preview2["suggested_column_mapping"],
            "import_mode": "merge",
            "duplicate_behavior": "skip",
            "dry_run": True,
        },
    ).json()
    assert dry["new_rows"] == 1
    assert dry["unique_checklist_entries"] == 2

    merged = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/import",
        json={
            "import_token": preview2["import_token"],
            "sheet_name": preview2["selected_sheet"],
            "header_row": preview2["detected_header_row"],
            "column_mapping": preview2["suggested_column_mapping"],
            "import_mode": "merge",
            "duplicate_behavior": "skip",
        },
    )
    assert merged.status_code == 200, merged.text
    assert merged.json()["checklist_card_count"] == 3


def test_merge_does_not_overwrite_populated_with_blanks(
    client: TestClient, db_session: Session
) -> None:
    token_store.clear_all_for_tests()
    created = _create_set(client, name="No Blank Overwrite")
    card_set_id = created["card_set"]["id"]
    xlsx = _xlsx_bytes(
        [
            ["Card #", "Player", "Team", "Subset", "Parallel"],
            ["5", "Filled", "NYK", "Base Set", ""],
        ]
    )
    preview = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/preview",
        files={"file": ("c.xlsx", xlsx, "application/octet-stream")},
    ).json()
    client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/import",
        json={
            "import_token": preview["import_token"],
            "sheet_name": preview["selected_sheet"],
            "header_row": preview["detected_header_row"],
            "column_mapping": preview["suggested_column_mapping"],
            "import_mode": "replace",
        },
    )
    xlsx2 = _xlsx_bytes(
        [
            ["Card #", "Player", "Team", "Subset", "Parallel"],
            ["5", "Filled", "", "Base Set", ""],
        ]
    )
    preview2 = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/preview",
        files={"file": ("d.xlsx", xlsx2, "application/octet-stream")},
    ).json()
    client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/import",
        json={
            "import_token": preview2["import_token"],
            "sheet_name": preview2["selected_sheet"],
            "header_row": preview2["detected_header_row"],
            "column_mapping": preview2["suggested_column_mapping"],
            "import_mode": "merge",
            "duplicate_behavior": "update",
        },
    )
    checklist = client.get(
        f"/api/collections/{created['id']}/checklist"
    ).json()
    row = next(i for i in checklist["items"] if i["card_number"] == "5")
    assert row["team"] == "NYK"


def test_shared_checklist_two_collections(client: TestClient) -> None:
    token_store.clear_all_for_tests()
    first = _create_set(client, name="Shared Hoops")
    card_set_id = first["card_set"]["id"]
    parent2 = client.post("/api/collections", json={"name": "Girlfriend"}).json()
    second = client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent2["id"],
            "provider": "cardsight",
            "provider_release_id": first["card_set"]["provider_release_id"],
            "display_name": "Girlfriend's NBA Hoops",
            "year": "2025-26",
            "manufacturer": "Topps",
            "sport": "Basketball",
            "brand": "Hoops",
        },
    ).json()
    assert second["card_set"]["id"] == card_set_id

    xlsx = _xlsx_bytes(
        [
            ["Card #", "Player", "Team", "Subset", "Parallel"],
            ["1", "Shared", "NYK", "Base Set", ""],
        ]
    )
    preview = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/preview",
        files={"file": ("shared.xlsx", xlsx, "application/octet-stream")},
    ).json()
    client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/import",
        json={
            "import_token": preview["import_token"],
            "sheet_name": preview["selected_sheet"],
            "header_row": preview["detected_header_row"],
            "column_mapping": preview["suggested_column_mapping"],
            "import_mode": "replace",
        },
    )
    client.post(
        "/api/cards",
        json={
            "sport": "basketball",
            "player_name": "Shared",
            "year": 2025,
            "manufacturer": "Topps",
            "set_name": "NBA Hoops",
            "card_number": "1",
            "subset": "Base Set",
            "collection_id": first["id"],
        },
    )
    p1 = client.get(f"/api/collections/{first['id']}/progress").json()
    p2 = client.get(f"/api/collections/{second['id']}/progress").json()
    assert p1["unique_owned_count"] == 1
    assert p2["unique_owned_count"] == 0
    assert p1["checklist_card_count"] == p2["checklist_card_count"] == 1


def test_manual_links_reconciled_on_replace(client: TestClient) -> None:
    token_store.clear_all_for_tests()
    created = _create_set(client, name="Link Reconcile")
    card_set_id = created["card_set"]["id"]
    xlsx = _xlsx_bytes(
        [
            ["Card #", "Player", "Team", "Subset", "Parallel"],
            ["9", "Link Me", "NYK", "Base Set", ""],
            ["9", "Other", "BOS", "Kaboom", ""],
        ]
    )
    preview = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/preview",
        files={"file": ("link.xlsx", xlsx, "application/octet-stream")},
    ).json()
    client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/import",
        json={
            "import_token": preview["import_token"],
            "sheet_name": preview["selected_sheet"],
            "header_row": preview["detected_header_row"],
            "column_mapping": preview["suggested_column_mapping"],
            "import_mode": "replace",
        },
    )
    owned = client.post(
        "/api/cards",
        json={
            "sport": "basketball",
            "player_name": "Mystery",
            "year": 2025,
            "manufacturer": "Topps",
            "set_name": "NBA Hoops",
            "card_number": "9",
            "collection_id": created["id"],
        },
    ).json()
    checklist = client.get(f"/api/collections/{created['id']}/checklist").json()
    target = next(i for i in checklist["items"] if i["player_name"] == "Link Me")
    client.post(
        f"/api/collections/{created['id']}/checklist/{target['id']}/link",
        json={"owned_card_id": owned["id"]},
    )

    # Replace with same identities
    preview2 = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/preview",
        files={"file": ("link2.xlsx", xlsx, "application/octet-stream")},
    ).json()
    result = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/import",
        json={
            "import_token": preview2["import_token"],
            "sheet_name": preview2["selected_sheet"],
            "header_row": preview2["detected_header_row"],
            "column_mapping": preview2["suggested_column_mapping"],
            "import_mode": "replace",
        },
    ).json()
    assert result["links_preserved"] == 1
    progress = client.get(f"/api/collections/{created['id']}/progress").json()
    assert progress["unique_owned_count"] == 1
    assert progress["ambiguous_owned_count"] == 0


def test_file_preview_import_zero_external_http(client: TestClient, monkeypatch) -> None:
    token_store.clear_all_for_tests()
    created = _create_set(client, name="No HTTP")
    card_set_id = created["card_set"]["id"]
    calls = {"n": 0}

    class Boom(httpx.Client):
        def __init__(self, *a, **k):
            calls["n"] += 1
            raise RuntimeError("no http")

    monkeypatch.setattr(httpx, "Client", Boom)
    xlsx = _xlsx_bytes(
        [["Card #", "Player"], ["1", "A"]]
    )
    preview = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/preview",
        files={"file": ("z.xlsx", xlsx, "application/octet-stream")},
    )
    assert preview.status_code == 200
    body = preview.json()
    imported = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/import",
        json={
            "import_token": body["import_token"],
            "sheet_name": body["selected_sheet"],
            "header_row": body["detected_header_row"],
            "column_mapping": body["suggested_column_mapping"],
            "import_mode": "replace",
        },
    )
    assert imported.status_code == 200
    assert calls["n"] == 0
    # Token cleaned up
    again = client.post(
        f"/api/card-sets/{card_set_id}/checklist-file/import",
        json={
            "import_token": body["import_token"],
            "sheet_name": body["selected_sheet"],
            "header_row": 0,
            "column_mapping": body["suggested_column_mapping"],
            "import_mode": "replace",
            "dry_run": True,
        },
    )
    assert again.status_code == 400
