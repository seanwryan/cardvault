"""Recognition Engine orchestrator — Workbook → CanonicalChecklist."""

from __future__ import annotations

from typing import Optional

from app.services.checklist_file_parse import ParsedWorkbook
from app.services.checklist_recognition.canonical_builder import build_canonical_checklist
from app.services.checklist_recognition.column_interpreter import (
    meanings_to_legacy_mapping,
    sectioned_default_meanings,
)
from app.services.checklist_recognition.pattern_store import (
    build_fingerprint,
    find_similar_pattern,
    save_fingerprint,
)
from app.services.checklist_recognition.recognition_models import (
    RecognitionReport,
    RecognitionResult,
)
from app.services.checklist_recognition.rules import RuleRegistry, default_registry
from app.services.checklist_recognition.sheet_classifier import classify_sheets
from app.services.checklist_recognition.workbook_analyzer import analyze_workbook_structure


def recognize_workbook(
    parsed: ParsedWorkbook,
    *,
    registry: Optional[RuleRegistry] = None,
    persist_pattern: bool = True,
) -> RecognitionResult:
    """Run the full recognition pipeline. Makes zero external calls."""
    reg = registry or default_registry()
    workbook = analyze_workbook_structure(parsed, registry=reg)
    sheets = classify_sheets(parsed, registry=reg)
    checklist, builder = build_canonical_checklist(
        parsed, workbook=workbook, sheets=sheets
    )

    canonical = next((s for s in sheets if s.purpose == "canonical"), None)
    strategy = (
        builder.get("strategy")
        or (canonical.strategy if canonical else None)
        or "conventional_table"
    )
    section_count = int(
        builder.get("section_count")
        or (canonical.section_count if canonical else 0)
        or 0
    )
    sectioned = strategy == "sectioned_sheet"
    if sectioned:
        mapping = meanings_to_legacy_mapping(
            sectioned_default_meanings(),
            sectioned=True,
        )
    else:
        from app.services.checklist_recognition.column_interpreter import interpret_columns

        canonical_sheet = None
        if canonical:
            for sheet in parsed.sheets:
                if sheet.name == canonical.name:
                    canonical_sheet = sheet
                    break
        meanings = interpret_columns(canonical_sheet) if canonical_sheet else {}
        mapping = meanings_to_legacy_mapping(meanings, sectioned=False)

    reasons = []
    if canonical:
        reasons.append(f"Selected '{canonical.name}' as the complete checklist source.")
        reasons.extend(canonical.reasons[:3])
    if checklist.entries:
        ratio = 1.0
        reasons.append(
            f"{len(checklist.entries)} unique checklist entries recognized."
        )
    if sectioned and section_count:
        reasons.append(f"Recognized {section_count} checklist sections.")

    enrichment = [s for s in sheets if s.purpose == "enrichment"]
    if enrichment and canonical:
        reasons.append(
            f"Treated '{enrichment[0].name}' as enrichment (not a second checklist)."
        )

    raw_warnings = list(builder.get("warnings") or [])
    # Soft-filter technical merge conflicts from user-facing warnings.
    user_warnings = [
        w
        for w in raw_warnings
        if not w.startswith("Conflict on ")
        and "Confirmed category metadata" not in w
    ]

    card_count = len(checklist.entries)
    valid_ratio = 1.0 if card_count else 0.0
    confidence = "low"
    requires_user_input = True
    specific_questions = []
    if (
        canonical
        and card_count
        and valid_ratio >= 0.9
        and (
            (sectioned and section_count >= 1)
            or (not sectioned and (canonical.header_score >= 5 or card_count >= 20))
        )
    ):
        confidence = "high"
        requires_user_input = False
    elif card_count and card_count >= 20:
        confidence = "medium"
        requires_user_input = True
        specific_questions.append(
            f"Use '{canonical.name}' as the source sheet?" if canonical else "Confirm the source sheet."
        )
    else:
        confidence = "low"
        requires_user_input = True
        specific_questions.append("Choose the worksheet and map columns manually.")

    fp = build_fingerprint(
        workbook,
        sheets,
        strategy=strategy,
        section_count=section_count,
        column_order=[k for k, v in mapping.items() if v],
        card_count=card_count,
    )
    pattern_match = find_similar_pattern(fp)
    if persist_pattern:
        saved = save_fingerprint(fp)
        pattern_match = pattern_match or saved

    if pattern_match and confidence == "medium":
        confidence = "high"
        requires_user_input = False
        reasons.append(f"Matched known layout pattern ({pattern_match}).")

    # Metadata inference counts for report
    meta_counts = {
        "rookie": sum(1 for e in checklist.entries if e.rookie_card),
        "autograph": sum(1 for e in checklist.entries if e.autograph),
        "memorabilia": sum(1 for e in checklist.entries if e.memorabilia),
        "numbered": sum(1 for e in checklist.entries if e.is_numbered),
    }

    workbook_type = None
    if sectioned and card_count >= 300:
        workbook_type = "sectioned_sports_checklist"
    elif sectioned:
        workbook_type = "sectioned_checklist"
    elif strategy == "conventional_table":
        workbook_type = "tabular_checklist"

    recommendations = []
    if confidence == "high":
        recommendations.append("Ready to import")
    elif confidence == "medium":
        recommendations.append("Review the recognized sheet, then import")
    else:
        recommendations.append("Open advanced mapping to finish recognition")

    report = RecognitionReport(
        overall_confidence=confidence,
        recognized_workbook_type=workbook_type,
        recognized_sheets=[
            {
                "name": s.name,
                "purpose": s.purpose,
                "confidence": s.confidence,
                "reasons": list(s.reasons),
            }
            for s in sheets
        ],
        recognized_sections=section_count,
        recognized_columns=dict(mapping),
        metadata_inferred=meta_counts,
        warnings=user_warnings,
        recommendations=recommendations,
        reasons=reasons,
        pattern_match=pattern_match,
        requires_user_input=requires_user_input,
        specific_questions=specific_questions,
    )

    return RecognitionResult(
        workbook=workbook,
        sheets=list(sheets),
        checklist=checklist,
        report=report,
        inferred_mapping=mapping,
        recommended_import_strategy=strategy or "conventional_table",
        pattern_fingerprint=fp,
    )
