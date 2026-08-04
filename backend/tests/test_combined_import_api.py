"""Combined import multipart preview/confirm API tests."""

from pathlib import Path

from fastapi.testclient import TestClient

FIXTURE_XLSX = (
    Path(__file__).parent
    / "fixtures"
    / "synthetic_demo_basketball_checklist.xlsx"
)
FIXTURE_MASTER = (
    Path(__file__).parent
    / "fixtures"
    / "synthetic_demo_master_card_list.txt"
)


def _card_set_id(client: TestClient, suffix: str) -> str:
    parent = client.post("/api/collections", json={"name": f"Basketball {suffix}"}).json()
    response = client.post(
        "/api/collections/from-card-set",
        json={
            "parent_id": parent["id"],
            "provider": "local",
            "provider_release_id": f"rel-combined-{suffix}",
            "display_name": "2025-26 Demo Basketball",
            "year": "2025-26",
            "manufacturer": "Example Brand",
            "sport": "Basketball",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["card_set"]["id"]


def test_combined_preview_multipart_with_both_files(client: TestClient) -> None:
    assert FIXTURE_XLSX.exists(), "Synthetic XLSX fixture missing"
    assert FIXTURE_MASTER.exists(), "Synthetic master list fixture missing"
    card_set_id = _card_set_id(client, "both-files")

    response = client.post(
        f"/api/card-sets/{card_set_id}/imports/combined/preview",
        files={
            "checklist_file": (
                FIXTURE_XLSX.name,
                FIXTURE_XLSX.read_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
            "master_list_file": (
                FIXTURE_MASTER.name,
                FIXTURE_MASTER.read_bytes(),
                "text/plain",
            ),
        },
        data={"smart_import": "true"},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["checklist_entries_found"] > 0
    assert payload["master_list_present"] is True
    assert payload["variant_definitions_found"] > 0
    assert payload.get("import_token")
    all_groups = payload.get("all_groups") or (
        (payload.get("auto_accepted_groups") or []) + (payload.get("groups") or [])
    )
    names = {g["master_group_name"] for g in all_groups}
    assert any("Jam Packed" == n or "Jam" in n for n in names)
    finals = next((g for g in all_groups if "Finals" in g["master_group_name"]), None)
    assert finals is not None
    assert finals["has_standard"] is False
    # Exact/high confidence matches should not appear in the review list
    review_names = {g["master_group_name"] for g in payload.get("groups") or []}
    if finals["confidence"] in {"exact", "high"}:
        assert finals["master_group_name"] not in review_names


def test_combined_preview_accepts_master_list_text_form(client: TestClient) -> None:
    assert FIXTURE_XLSX.exists()
    card_set_id = _card_set_id(client, "text-master")
    response = client.post(
        f"/api/card-sets/{card_set_id}/imports/combined/preview",
        files={
            "checklist_file": (
                FIXTURE_XLSX.name,
                FIXTURE_XLSX.read_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
        },
        data={
            "master_list_text": "Jam Packed\n15 cards\n\nParallels\nGreen Demo\n",
            "smart_import": "true",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["master_list_present"] is True


def test_combined_preview_checklist_only_still_works(client: TestClient) -> None:
    assert FIXTURE_XLSX.exists()
    card_set_id = _card_set_id(client, "checklist-only")
    response = client.post(
        f"/api/card-sets/{card_set_id}/imports/combined/preview",
        files={
            "checklist_file": (
                FIXTURE_XLSX.name,
                FIXTURE_XLSX.read_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
        },
        data={"smart_import": "true"},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["checklist_entries_found"] > 0
    assert payload["master_list_present"] is False
