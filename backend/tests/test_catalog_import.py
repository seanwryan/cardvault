"""Tests for local catalog CSV import and provider search."""

from pathlib import Path

from fastapi.testclient import TestClient

SAMPLE_CSV = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "catalog_examples"
    / "2025-26_topps_nba_hoops_sample.csv"
)


def _csv_bytes(extra_rows: str = "") -> bytes:
    content = SAMPLE_CSV.read_text(encoding="utf-8")
    if extra_rows:
        content = content.rstrip() + "\n" + extra_rows
    return content.encode("utf-8")


def test_csv_validation_success(client: TestClient) -> None:
    response = client.post(
        "/api/catalog/imports/validate",
        files={"file": ("sample.csv", _csv_bytes(), "text/csv")},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["dry_run"] is True
    assert data["valid"] == 10
    assert data["invalid"] == 0
    assert data["inserted"] == 0


def test_missing_required_columns(client: TestClient) -> None:
    bad = "sport,player_name\nbasketball,Test\n"
    response = client.post(
        "/api/catalog/imports/validate",
        files={"file": ("bad.csv", bad.encode("utf-8"), "text/csv")},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] == 0
    assert data["invalid"] >= 1
    assert any("Missing required columns" in e["message"] for e in data["errors"])


def test_invalid_rows(client: TestClient) -> None:
    bad_row = (
        "basketball,2025-26,2025,Topps,NBA Hoops,,999,,New York Knicks,,,false,false,false,,,"
        "CardVault Dev Sample,,,\n"
    )
    response = client.post(
        "/api/catalog/imports/validate",
        files={"file": ("bad.csv", _csv_bytes(bad_row), "text/csv")},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["invalid"] >= 1
    assert any(e["row_number"] > 0 for e in data["errors"])


def test_boolean_parsing(client: TestClient) -> None:
    row = (
        "basketball,2025-26,2025,Topps,NBA Hoops,,200,Test Rookie,Team X,,,yes,true,0,,,"
        "CardVault Dev Sample,,,\n"
    )
    response = client.post(
        "/api/catalog/imports",
        params={"confirm": True},
        files={"file": ("bools.csv", _csv_bytes(row), "text/csv")},
    )
    assert response.status_code == 200
    assert response.json()["inserted"] >= 1

    search = client.get("/api/catalog/search", params={"q": "Test Rookie 200"})
    assert search.status_code == 200
    match = next(r for r in search.json()["results"] if r["player_name"] == "Test Rookie")
    assert match["rookie_card"] is True
    assert match["autograph"] is True
    assert match["memorabilia"] is False


def test_duplicate_detection_in_file(client: TestClient) -> None:
    dup = (
        "basketball,2025-26,2025,Topps,NBA Hoops,,148,Mitchell Robinson,New York Knicks,,,"
        "false,false,false,,,CardVault Dev Sample,,,\n"
    )
    response = client.post(
        "/api/catalog/imports/validate",
        files={"file": ("dup.csv", _csv_bytes(dup), "text/csv")},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["duplicate"] >= 1


def test_dry_run_does_not_write(client: TestClient) -> None:
    before = client.get("/api/catalog/sets").json()
    response = client.post(
        "/api/catalog/imports/validate",
        files={"file": ("sample.csv", _csv_bytes(), "text/csv")},
    )
    assert response.status_code == 200
    assert response.json()["inserted"] == 0
    after = client.get("/api/catalog/sets").json()
    assert len(after) == len(before)


def test_successful_import(client: TestClient) -> None:
    response = client.post(
        "/api/catalog/imports",
        params={"confirm": True},
        files={"file": ("sample.csv", _csv_bytes(), "text/csv")},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["confirmed"] is True
    assert data["inserted"] == 10
    assert data["skipped"] == 0
    assert data["integration_run_id"]

    sets = client.get("/api/catalog/sets").json()
    assert len(sets) == 1
    assert sets[0]["product_name"] == "NBA Hoops"
    assert sets[0]["card_count"] == 10

    run = client.get(f"/api/integrations/runs/{data['integration_run_id']}").json()
    assert run["integration_type"] == "catalog_import"
    assert run["direction"] == "inbound"
    assert run["created_count"] == 10


def test_import_rejected_rows_create_run_items(client: TestClient) -> None:
    bad_and_good = (
        "basketball,2025-26,2025,Topps,NBA Hoops,,301,,Team Y,,,false,false,false,,,"
        "CardVault Dev Sample,,,\n"
        "basketball,2025-26,2025,Topps,NBA Hoops,,302,Valid Player,Team Y,,,false,false,false,,,"
        "CardVault Dev Sample,,,\n"
    )
    response = client.post(
        "/api/catalog/imports",
        params={"confirm": True},
        files={"file": ("partial.csv", _csv_bytes(bad_and_good), "text/csv")},
    )
    data = response.json()
    assert data["integration_run_id"]
    items = client.get(
        f"/api/integrations/runs/{data['integration_run_id']}/items",
        params={"status": "failed"},
    ).json()
    assert items["total"] >= 1


def test_idempotent_reimport(client: TestClient) -> None:
    first = client.post(
        "/api/catalog/imports",
        params={"confirm": True},
        files={"file": ("sample.csv", _csv_bytes(), "text/csv")},
    )
    assert first.json()["inserted"] == 10

    second = client.post(
        "/api/catalog/imports",
        params={"confirm": True},
        files={"file": ("sample.csv", _csv_bytes(), "text/csv")},
    )
    assert second.status_code == 200
    data = second.json()
    assert data["inserted"] == 0
    assert data["skipped"] == 10


def test_partial_failure_reporting(client: TestClient) -> None:
    bad_and_good = (
        "basketball,2025-26,2025,Topps,NBA Hoops,,301,,Team Y,,,false,false,false,,,"
        "CardVault Dev Sample,,,\n"
        "basketball,2025-26,2025,Topps,NBA Hoops,,302,Valid Player,Team Y,,,false,false,false,,,"
        "CardVault Dev Sample,,,\n"
    )
    response = client.post(
        "/api/catalog/imports",
        params={"confirm": True},
        files={"file": ("partial.csv", _csv_bytes(bad_and_good), "text/csv")},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["inserted"] >= 1
    assert data["invalid"] >= 1
    assert any(e["message"] for e in data["errors"])


def test_import_requires_confirm(client: TestClient) -> None:
    response = client.post(
        "/api/catalog/imports",
        params={"confirm": False},
        files={"file": ("sample.csv", _csv_bytes(), "text/csv")},
    )
    assert response.status_code == 400


def test_local_search_by_player(client: TestClient) -> None:
    client.post(
        "/api/catalog/imports",
        params={"confirm": True},
        files={"file": ("sample.csv", _csv_bytes(), "text/csv")},
    )
    response = client.get("/api/catalog/search", params={"q": "Mitchell Robinson"})
    assert response.status_code == 200
    results = response.json()["results"]
    assert any(
        r["player_name"] == "Mitchell Robinson" and r["provider"] == "local"
        for r in results
    )


def test_local_search_by_card_number(client: TestClient) -> None:
    client.post(
        "/api/catalog/imports",
        params={"confirm": True},
        files={"file": ("sample.csv", _csv_bytes(), "text/csv")},
    )
    response = client.get(
        "/api/catalog/search",
        params={"q": "Mitchell Robinson 148"},
    )
    assert response.status_code == 200
    match = response.json()["results"][0]
    assert match["card_number"] == "148"
    assert match["player_name"] == "Mitchell Robinson"


def test_local_search_by_season_product_player(client: TestClient) -> None:
    client.post(
        "/api/catalog/imports",
        params={"confirm": True},
        files={"file": ("sample.csv", _csv_bytes(), "text/csv")},
    )
    response = client.get(
        "/api/catalog/search",
        params={"q": "2025-26 Topps NBA Hoops Mitchell Robinson 148"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["count"] >= 1
    match = data["results"][0]
    assert match["provider"] == "local"
    assert match["sport"] == "basketball"
    assert match["player_name"] == "Mitchell Robinson"
    assert match["year"] == 2025
    assert match["manufacturer"] == "Topps"
    assert match["set_name"] == "NBA Hoops"
    assert match["card_number"] == "148"
    assert match["team"] == "New York Knicks"


def test_combined_provider_includes_mock_and_local(client: TestClient) -> None:
    client.post(
        "/api/catalog/imports",
        params={"confirm": True},
        files={"file": ("sample.csv", _csv_bytes(), "text/csv")},
    )
    local = client.get("/api/catalog/search", params={"q": "Mitchell Robinson"}).json()
    mock = client.get("/api/catalog/search", params={"q": "Allen Iverson"}).json()
    assert any(r["provider"] == "local" for r in local["results"])
    assert any(r["provider"] == "mock" for r in mock["results"])


def test_unknown_local_catalog_card(client: TestClient) -> None:
    response = client.get("/api/catalog/cards/local/does-not-exist")
    assert response.status_code == 404


def test_no_invented_valuation_for_local_records(client: TestClient) -> None:
    client.post(
        "/api/catalog/imports",
        params={"confirm": True},
        files={"file": ("sample.csv", _csv_bytes(), "text/csv")},
    )
    search = client.get(
        "/api/catalog/search",
        params={"q": "Mitchell Robinson 148"},
    ).json()
    local_card = next(r for r in search["results"] if r["provider"] == "local")
    response = client.get(
        f"/api/catalog/cards/local/{local_card['provider_card_id']}/valuation"
    )
    assert response.status_code == 404
    assert "no pricing source" in response.json()["detail"].lower()


def test_list_set_cards(client: TestClient) -> None:
    client.post(
        "/api/catalog/imports",
        params={"confirm": True},
        files={"file": ("sample.csv", _csv_bytes(), "text/csv")},
    )
    sets = client.get("/api/catalog/sets").json()
    set_id = sets[0]["id"]
    cards = client.get(f"/api/catalog/sets/{set_id}/cards", params={"q": "Robinson"}).json()
    assert len(cards) == 1
    assert cards[0]["player_name"] == "Mitchell Robinson"
