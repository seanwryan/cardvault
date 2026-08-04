"""Stage 4 — infer semantic column meanings."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from app.services.checklist_file_columns import (
    detect_header_row,
    suggest_column_mapping,
    suggest_field_for_header,
)
from app.services.checklist_file_parse import SheetGrid
from app.services.checklist_recognition.recognition_models import ColumnMeaning

# Map target fields → recognition semantic names
_FIELD_TO_MEANING = {
    "card_number": "card_number",
    "player_name": "player",
    "team": "team",
    "subset": "subset",
    "parallel": "parallel",
    "variation": "variation",
    "rookie_card": "rookie",
    "autograph": "autograph",
    "memorabilia": "memorabilia",
    "print_run": "serial_number",
    "notes": "notes",
}


def interpret_columns(sheet: SheetGrid) -> Dict[str, ColumnMeaning]:
    header_row, headers, header_score = detect_header_row(sheet.rows)
    mapping = suggest_column_mapping(headers)
    meanings: Dict[str, ColumnMeaning] = {}
    for field, header in mapping.items():
        meaning = _FIELD_TO_MEANING.get(field)
        if not meaning:
            continue
        if not header:
            continue
        conf = "high" if header_score >= 5 else "medium" if header_score >= 2 else "low"
        meanings[meaning] = ColumnMeaning(
            field=meaning,
            source_header=header,
            confidence=conf,
            reasons=[f"Header '{header}' mapped to {meaning}"],
        )
    # Value-distribution boost: if no headers but 3 columns look like # / player / team
    if header_score < 2 and not meanings:
        meanings = _infer_from_values(sheet)
    return meanings


def sectioned_default_meanings() -> Dict[str, ColumnMeaning]:
    return {
        "card_number": ColumnMeaning(
            "card_number", "Column A", "high", ["Sectioned layout: column A = card number"]
        ),
        "player": ColumnMeaning(
            "player", "Column B", "high", ["Sectioned layout: column B = player"]
        ),
        "team": ColumnMeaning(
            "team", "Column C", "medium", ["Sectioned layout: column C = team"]
        ),
        "subset": ColumnMeaning(
            "subset", "Section title", "high", ["Subset inferred from section titles"]
        ),
    }


def meanings_to_legacy_mapping(
    meanings: Dict[str, ColumnMeaning],
    *,
    sectioned: bool,
) -> Dict[str, Optional[str]]:
    if sectioned:
        return {
            "card_number": "Column A",
            "player_name": "Column B",
            "team": "Column C",
            "subset": "Section title",
            "parallel": None,
        }
    reverse = {
        "card_number": "card_number",
        "player": "player_name",
        "team": "team",
        "subset": "subset",
        "parallel": "parallel",
        "variation": "variation",
        "rookie": "rookie_card",
        "autograph": "autograph",
        "memorabilia": "memorabilia",
        "serial_number": "print_run",
        "notes": "notes",
    }
    out: Dict[str, Optional[str]] = {
        "card_number": None,
        "player_name": None,
        "team": None,
        "subset": None,
        "parallel": None,
    }
    for meaning, col in meanings.items():
        field = reverse.get(meaning)
        if field:
            out[field] = col.source_header
    return out


def _infer_from_values(sheet: SheetGrid) -> Dict[str, ColumnMeaning]:
    # Conservative: only claim number/player/team when many rows look card-like.
    from app.services.checklist_recognition.section_detector import detect_rows

    rows = detect_rows(sheet)
    cards = [r for r in rows if r.row_type == "card"]
    if len(cards) < 8:
        return {}
    return {
        "card_number": ColumnMeaning(
            "card_number", "Column A", "medium", ["Value pattern suggests card numbers in col A"]
        ),
        "player": ColumnMeaning(
            "player", "Column B", "medium", ["Value pattern suggests players in col B"]
        ),
        "team": ColumnMeaning(
            "team", "Column C", "low", ["Value pattern suggests teams in col C"]
        ),
    }
