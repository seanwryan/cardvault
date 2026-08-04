"""Regression: prose, ranges, and odds must not become checklist groups."""

from pathlib import Path

from app.services.combined_import import preview_from_texts
from app.services.master_list_parse import (
    classify_line,
    parse_master_list,
    parse_variant_line,
)

FIXTURE = (
    Path(__file__).parent
    / "fixtures"
    / "synthetic_demo_master_card_list.txt"
)

PROBLEM_LINES = [
    "Here’s a synthetic demo checklist for CardVault automated tests only.",
    "Base: #s 1-260",
    "Highlights: #s 261-270",
    "All-Stars: #s 271-300",
    "Hobby – 1:74; Jumbo – 1:18",
    "Hobby – 1:1,994; Jumbo – 1:474",
    "Hobby – 1:19,650; Jumbo – 1:4,800",
    "Value 1:20; Hanger 1:3; Fanatics 1:26",
    "Value – 1:17; Hanger – 1:3; Fanatics – 1:22",
]

XLSX_NAMES = [
    "Base Set",
    "Base - Highlights",
    "Base - All-Stars",
    "Bounce House",
    "Jam Packed",
    "Hoops Rookie Signatures",
    "Oasis",
    "Finals Pursuit",
]


def test_classify_problem_lines():
    assert classify_line(PROBLEM_LINES[0], 1).kind == "introductory_prose"
    assert classify_line(PROBLEM_LINES[1], 2).kind == "range_description"
    assert classify_line(PROBLEM_LINES[2], 3).kind == "range_description"
    assert classify_line(PROBLEM_LINES[3], 4).kind == "range_description"
    for line in PROBLEM_LINES[4:]:
        assert classify_line(line, 1).kind == "odds_line", line


def test_parenthetical_odds_still_parse_on_variant_lines():
    parsed = parse_variant_line(
        "Rainbow Yellow /275 (Hobby – 1:86; Jumbo – 1:13)",
        sort_order=0,
    )
    assert parsed is not None
    assert parsed.name == "Rainbow Yellow"
    assert parsed.serial_limit == 275
    assert parsed.odds_text == "Hobby – 1:86; Jumbo – 1:13"


def test_problem_lines_do_not_become_groups():
    text = FIXTURE.read_text(encoding="utf-8")
    parsed = parse_master_list(text, xlsx_group_names=XLSX_NAMES)
    names = {g.name for g in parsed.groups}
    for line in PROBLEM_LINES:
        assert line not in names
        assert not any(line in g.name for g in parsed.groups)

    # Odds-only lines must never own variants
    for group in parsed.groups:
        assert "1:" not in group.name
        assert not group.name.startswith("Hobby")
        assert not group.name.startswith("Value")
        assert not group.name.startswith("Base:")
        assert "synthetic demo checklist" not in group.name.casefold()
        assert "easy-to-scroll" not in group.name.casefold()


def test_base_set_owns_variants_not_ranges():
    text = FIXTURE.read_text(encoding="utf-8")
    parsed = parse_master_list(text, xlsx_group_names=XLSX_NAMES)
    base = next(g for g in parsed.groups if g.name == "Base Set")
    variant_names = {v.name for v in base.variants}
    assert "Rainbow" in variant_names
    assert "Rainbow Yellow" in variant_names
    assert "Pixel Burst Platinum" in variant_names
    assert len(base.range_metadata) == 3
    labels = {r.range_label for r in base.range_metadata}
    assert "Base" in labels
    assert "Highlights" in labels
    assert "All-Stars" in labels

    highlights = next(g for g in parsed.groups if "Highlights" in g.name)
    assert highlights.name != "Highlights: #s 261-270"
    assert {v.name for v in highlights.variants} >= {"Rainbow", "Rainbow Yellow"}

    all_stars = next(g for g in parsed.groups if "All-Stars" in g.name)
    assert "All-Stars: #s" not in all_stars.name
    # Base Set variants stay on Base Set, not stolen by range lines
    assert "Pixel Burst Platinum" not in {v.name for v in all_stars.variants}


def test_jam_packed_and_finals_ownership():
    text = FIXTURE.read_text(encoding="utf-8")
    parsed = parse_master_list(text, xlsx_group_names=XLSX_NAMES)
    jam = next(g for g in parsed.groups if g.name == "Jam Packed")
    jam_names = {v.name for v in jam.variants}
    assert jam_names == {
        "Green Hoops",
        "Orange Hoops",
        "Light Burst",
        "Light Burst Purple",
        "Light Burst Platinum",
    }
    assert "Rainbow" not in jam_names

    hrs = next(g for g in parsed.groups if g.name == "Hoops Rookie Signatures")
    assert hrs.category == "autograph"

    finals = next(g for g in parsed.groups if g.name == "Finals Pursuit")
    assert finals.has_standard is False
    assert finals.variant_section == "version"
    assert "NBA Champions Team" in {v.name for v in finals.variants}


def test_preview_review_count_zero_and_no_fake_review_rows():
    text = FIXTURE.read_text(encoding="utf-8")
    rows = []
    for name, count in [
        ("Base Set", 260),
        ("Base - Highlights", 10),
        ("Base - All-Stars", 30),
        ("Bounce House", 25),
        ("Jam Packed", 15),
        ("Hoops Rookie Signatures", 40),
        ("Oasis", 25),
        ("Finals Pursuit", 100),
    ]:
        for i in range(count):
            rows.append(
                {
                    "subset_name": name,
                    "card_number": str(i + 1),
                    "player_name": f"Player {i}",
                }
            )
    preview = preview_from_texts(
        checklist_entry_count=sum(1 for _ in rows),
        xlsx_rows=rows,
        master_list_text=text,
    )
    assert preview["groups_needing_review"] == 0
    assert preview["groups_needing_review"] == len(preview["groups"])
    assert preview["master_list_groups_matched"] == 8
    review_names = {g["master_group_name"] for g in preview["groups"]}
    for line in PROBLEM_LINES:
        assert line not in review_names
    auto_names = {g["master_group_name"] for g in preview["auto_accepted_groups"]}
    assert "Jam Packed" in auto_names
    assert "Finals Pursuit" in auto_names
    assert preview["ignored_line_count"] >= 8

    finals = next(
        g for g in preview["all_groups"] if g["master_group_name"] == "Finals Pursuit"
    )
    assert finals["has_standard"] is False
    jam = next(g for g in preview["all_groups"] if g["master_group_name"] == "Jam Packed")
    jam_variant_names = {v["name"] for v in jam["variants"] if not v.get("is_standard")}
    assert jam_variant_names == {
        "Green Hoops",
        "Orange Hoops",
        "Light Burst",
        "Light Burst Purple",
        "Light Burst Platinum",
    }


def test_ebay_footer_lines_never_become_groups():
    footers = [
        "Shop for Hoops Signs on eBay",
        "Shop for Jam Packed inserts on eBay",
        "Shop for Oasis inserts on eBay",
        "Shop for Bounce House inserts on eBay",
        "Buy on Fanatics",
        "See also related products",
    ]
    for line in footers:
        assert classify_line(line, 1).kind == "footer", line

    text = "\n".join(
        [
            "Jam Packed",
            "15 cards",
            "",
            "Parallels",
            "Green Hoops",
            "",
            "Shop for Jam Packed inserts on eBay",
            "Shop for Oasis inserts on eBay",
            "",
            "Oasis",
            "25 cards",
            "",
            "Parallels",
            "",
            "Shop for Oasis inserts on eBay",
        ]
    )
    parsed = parse_master_list(
        text,
        xlsx_group_names=["Jam Packed", "Oasis", "Hoops Signs"],
    )
    names = [g.name for g in parsed.groups]
    assert names == ["Jam Packed", "Oasis"]
    for line in footers[:4]:
        assert line not in names

    jam = parsed.groups[0]
    assert {v.name for v in jam.variants} == {"Green Hoops"}
    assert jam.ambiguous is False

    oasis = parsed.groups[1]
    assert oasis.variants == []
    assert oasis.has_standard is True
    assert oasis.ambiguous is False
    assert not any("no variants parsed" in r for r in oasis.ambiguous_reasons)

    footer_diags = [
        d for d in parsed.ignored_diagnostics if d["classification"] == "footer"
    ]
    assert len(footer_diags) >= 3


def test_empty_parallels_after_footer_is_standard_only_not_ambiguous():
    text = "Quiet Insert\n10 cards\n\nParallels\n\nShop for Quiet Insert on eBay\n"
    parsed = parse_master_list(text, xlsx_group_names=["Quiet Insert"])
    assert len(parsed.groups) == 1
    group = parsed.groups[0]
    assert group.name == "Quiet Insert"
    assert group.variants == []
    assert group.has_standard is True
    assert group.ambiguous is False


def test_malformed_variants_still_mark_ambiguous():
    text = "Weird\n5 cards\n\nParallels\n!!!\n"
    parsed = parse_master_list(text, xlsx_group_names=["Weird"])
    group = parsed.groups[0]
    assert group.ambiguous is True
    assert any("malformed" in r or "no variants parsed" in r for r in group.ambiguous_reasons)


def test_standalone_problem_snippet_never_creates_groups():
    snippet = "\n".join(PROBLEM_LINES)
    parsed = parse_master_list(snippet, xlsx_group_names=XLSX_NAMES)
    assert parsed.groups == []
    kinds = {c.kind for c in parsed.classified_lines if c.kind != "blank"}
    assert "introductory_prose" in kinds
    assert "range_description" in kinds
    assert "odds_line" in kinds
