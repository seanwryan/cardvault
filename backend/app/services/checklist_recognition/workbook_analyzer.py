"""Stage 1 — describe a workbook without parsing card rows."""

from __future__ import annotations

from typing import List, Optional

from app.services.checklist_file_analyze import parse_metadata_from_filename
from app.services.checklist_file_parse import ParsedWorkbook
from app.services.checklist_recognition.recognition_models import (
    Observation,
    RecognitionWorkbook,
)
from app.services.checklist_recognition.rules import RuleRegistry, default_registry


def analyze_workbook_structure(
    parsed: ParsedWorkbook,
    *,
    registry: Optional[RuleRegistry] = None,
) -> RecognitionWorkbook:
    hints = parse_metadata_from_filename(parsed.file_name)
    sheet_names = [s.name for s in parsed.sheets]
    wb = RecognitionWorkbook(
        file_name=parsed.file_name,
        workbook_title=_title_from_hints(hints, parsed.file_name),
        sheet_count=len(parsed.sheets),
        sheet_names=sheet_names,
        filename_hints=hints,
        likely_sport=hints.get("sport"),
        likely_manufacturer=hints.get("manufacturer"),
        likely_release=hints.get("brand") or hints.get("set_name"),
        workbook_language="en",
    )

    # Light name-only candidates (refined later by sheet classifier)
    for name in sheet_names:
        low = name.strip().lower()
        if any(
            token in low
            for token in ("full checklist", "complete checklist", "master checklist")
        ) or low == "checklist":
            wb.candidate_canonical_sheets.append(name)
        if any(
            token in low for token in ("team", "odds", "base", "insert", "autograph", "parallel")
        ):
            wb.candidate_enrichment_sheets.append(name)

    reg = registry or default_registry()
    for rule in reg.workbook_rules:
        wb.observations.extend(rule.apply(wb))

    wb.observations.append(
        Observation(
            "sheet_count",
            f"Workbook contains {wb.sheet_count} sheet(s)",
            "high",
        )
    )
    return wb


def _title_from_hints(hints: dict, file_name: str) -> str:
    parts: List[str] = []
    for key in ("year", "manufacturer", "brand", "sport"):
        value = hints.get(key)
        if value:
            parts.append(str(value))
    if parts:
        return " ".join(parts)
    stem = file_name.rsplit(".", 1)[0].replace("-", " ").replace("_", " ")
    return stem.strip() or file_name
