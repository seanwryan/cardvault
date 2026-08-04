"""Tests for XLSX ↔ master-list group matching."""

from app.services.group_matching import build_xlsx_summaries, match_master_to_xlsx
from app.services.master_list_parse import parse_master_list


def _xlsx_rows():
    rows = []
    for i in range(1, 16):
        rows.append(
            {
                "subset_name": "Jam Packed",
                "card_number": f"JP-{i}",
                "player_name": f"Player {i}",
                "checklist_group": "insert",
            }
        )
    for i in range(1, 41):
        rows.append(
            {
                "subset_name": "Rookie Signatures",
                "card_number": f"HRS-{i}",
                "player_name": f"Rookie {i}",
                "checklist_group": "autograph",
            }
        )
    for i in range(1, 301):
        rows.append(
            {
                "subset_name": "Base Set",
                "card_number": str(i),
                "player_name": f"Base {i}",
                "checklist_group": "base",
            }
        )
    rows.append(
        {
            "subset_name": "Highlights",
            "card_number": "BH-1",
            "player_name": "Highlight Star",
            "checklist_group": "base",
        }
    )
    return rows


MASTER = """
Base Set
300 cards
Parallels
Rainbow

Base – Highlights
1 cards
Parallels
Rainbow

Jam Packed
15 cards
Parallels
Green Hoops
JP-1 Player 1, Team
JP-2 Player 2, Team

Hoops Rookie Signatures
40 cards
Parallels
Pixel Burst
HRS-1 Rookie 1, Team
HRS-2 Rookie 2, Team

Unknown Insert
5 cards
Parallels
Gold
"""


def test_exact_and_alias_and_unmatched():
    master = parse_master_list(MASTER)
    xlsx = build_xlsx_summaries(_xlsx_rows())
    matches = match_master_to_xlsx(master, xlsx)
    by_name = {m.master_group.name: m for m in matches}

    assert by_name["Jam Packed"].confidence == "exact"
    assert by_name["Jam Packed"].xlsx_group_name == "Jam Packed"

    hrs = by_name["Hoops Rookie Signatures"]
    assert hrs.xlsx_group_name == "Rookie Signatures"
    assert hrs.confidence in {"exact", "high"}

    highlights = by_name["Base – Highlights"]
    assert highlights.xlsx_group_name == "Highlights"
    assert highlights.confidence in {"exact", "high"}

    unknown = by_name["Unknown Insert"]
    assert unknown.confidence == "unmatched"
    assert unknown.xlsx_group_name is None


def test_variants_attach_only_to_matched_group_names():
    master = parse_master_list(MASTER)
    xlsx = build_xlsx_summaries(_xlsx_rows())
    matches = match_master_to_xlsx(master, xlsx)
    jam = next(m for m in matches if m.master_group.name == "Jam Packed")
    assert jam.variant_count >= 1
    assert all(
        v.name != "Pixel Burst" for v in jam.master_group.variants
    )


def test_weak_fuzzy_alone_does_not_merge():
    master = parse_master_list("Almost Jam\nParallels\nGreen\n")
    xlsx = build_xlsx_summaries(_xlsx_rows())
    matches = match_master_to_xlsx(master, xlsx)
    assert matches[0].confidence in {"unmatched", "review"}
    assert matches[0].xlsx_group_name is None or matches[0].confidence == "review"
