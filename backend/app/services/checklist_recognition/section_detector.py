"""Stage 3 — classify individual worksheet rows."""

from __future__ import annotations

import re
from typing import List, Optional, Sequence

from app.services.checklist_file_analyze import (
    classify_row_cells,
    normalize_player_name,
)
from app.services.checklist_file_parse import SheetGrid, normalize_cell_value
from app.services.checklist_recognition.recognition_models import ClassifiedRow

# Map legacy analyze types → recognition vocabulary
_TYPE_MAP = {
    "blank": "blank",
    "count_label": "count_label",
    "explanatory_note": "note",
    "section_title": "section_title",
    "header": "header",
    "card_row": "card",
    "unknown": "unknown",
}


def detect_rows(sheet: SheetGrid) -> List[ClassifiedRow]:
    rows: List[ClassifiedRow] = []
    section_context = False
    for index, row in enumerate(sheet.rows, start=1):
        cells = [(normalize_cell_value(c) if c is not None else None) for c in row[:4]]
        while len(cells) < 3:
            cells.append(None)
        a, b, c = cells[0], cells[1], cells[2]
        legacy = classify_row_cells(a, b, c, has_section_context=section_context)
        row_type = _TYPE_MAP.get(legacy, "unknown")
        confidence = _confidence_for(row_type, a, b, c)
        reasons = _reasons_for(row_type, a, b, c)
        if row_type == "section_title":
            section_context = True
        rows.append(
            ClassifiedRow(
                row_index=index,
                row_type=row_type,
                confidence=confidence,
                cells=cells,
                reasons=reasons,
            )
        )
    return rows


def summarize_row_signals(rows: Sequence[ClassifiedRow]) -> dict:
    section_count = sum(1 for r in rows if r.row_type == "section_title")
    card_rows = sum(1 for r in rows if r.row_type == "card")
    notes = sum(1 for r in rows if r.row_type == "note")
    counts = sum(1 for r in rows if r.row_type == "count_label")
    blanks = sum(1 for r in rows if r.row_type == "blank")
    return {
        "section_count": section_count,
        "card_rows": card_rows,
        "note_rows": notes,
        "count_labels": counts,
        "blank_rows": blanks,
        "has_section_pattern": section_count >= 1 and card_rows >= 5,
    }


def _confidence_for(
    row_type: str, a: Optional[str], b: Optional[str], c: Optional[str]
) -> str:
    if row_type in {"blank", "count_label", "section_title", "card"}:
        return "high"
    if row_type == "note":
        return "medium"
    if row_type == "header":
        return "medium"
    return "low"


def _reasons_for(
    row_type: str, a: Optional[str], b: Optional[str], c: Optional[str]
) -> List[str]:
    if row_type == "section_title":
        return [f"Single-cell title row: {a}"]
    if row_type == "count_label":
        return [f"Count label: {a}"]
    if row_type == "note":
        return [f"Explanatory note: {a}"]
    if row_type == "card":
        player = normalize_player_name(b) or b
        return [f"Card row {a} · {player}"]
    if row_type == "header":
        return ["Looks like a column header row"]
    return []
