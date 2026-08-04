"""Tests for master card list parser."""

from pathlib import Path

from app.services.master_list_parse import parse_master_list, parse_variant_line

FIXTURE = (
    Path(__file__).parent
    / "fixtures"
    / "synthetic_demo_master_card_list.txt"
)


def test_parse_variant_odds_and_serial():
    parsed = parse_variant_line(
        "Rainbow Yellow /275 (Hobby – 1:86; Jumbo – 1:13)",
        sort_order=0,
    )
    assert parsed is not None
    assert parsed.name == "Rainbow Yellow"
    assert parsed.serial_limit == 275
    assert parsed.one_of_one is False
    assert parsed.odds_text == "Hobby – 1:86; Jumbo – 1:13"


def test_parse_one_of_one():
    parsed = parse_variant_line("Pixel Burst Platinum 1/1")
    assert parsed is not None
    assert parsed.name == "Pixel Burst Platinum"
    assert parsed.serial_limit == 1
    assert parsed.one_of_one is True


def test_parse_master_list_fixture():
    text = FIXTURE.read_text(encoding="utf-8")
    result = parse_master_list(text)
    names = [g.name for g in result.groups]
    assert "Base Set" in names
    assert "Jam Packed" in names
    assert "Bounce House" in names
    assert "Hoops Rookie Signatures" in names
    assert "Finals Pursuit" in names

    jam = next(g for g in result.groups if g.name == "Jam Packed")
    assert jam.expected_card_count == 15
    assert jam.has_standard is True
    assert jam.variant_section == "parallel"
    assert any(v.name == "Green Hoops" for v in jam.variants)
    assert any(v.name == "Light Burst Purple" and v.serial_limit == 99 for v in jam.variants)

    finals = next(g for g in result.groups if g.name == "Finals Pursuit")
    assert finals.has_standard is False
    assert finals.variant_section == "version"
    assert {v.name for v in finals.variants} >= {
        "First Round",
        "Finals MVP",
        "NBA Champions Team",
    }

    # Shopping lines ignored; card rows captured
    assert any(r.card_number.startswith("JP-") for r in jam.card_rows)
    assert not any("Shop" in (w or "") for g in result.groups for w in [g.name])


def test_malformed_lines_do_not_crash():
    text = "Weird Group\nParallels\n\n   \n!!!\nRainbow /275\n"
    result = parse_master_list(text)
    assert any(g.name == "Weird Group" for g in result.groups)


def test_singular_parallel_heading():
    text = "Oasis\n25 cards\n\nParallel\nPlatinum 1/1\n"
    result = parse_master_list(text)
    oasis = result.groups[0]
    assert oasis.variant_section == "parallel"
    assert oasis.variants[0].one_of_one is True


def test_duplicate_variants_warned():
    text = "Base Set\nParallels\nRainbow\nRainbow\n"
    result = parse_master_list(text)
    assert any("Duplicate" in w for w in result.warnings)
    assert len(result.groups[0].variants) == 1


def test_source_order_preserved():
    text = FIXTURE.read_text(encoding="utf-8")
    result = parse_master_list(text)
    jam = next(g for g in result.groups if g.name == "Jam Packed")
    names = [v.name for v in jam.variants]
    assert names.index("Green Hoops") < names.index("Light Burst")
