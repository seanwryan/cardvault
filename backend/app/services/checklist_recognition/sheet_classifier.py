"""Stage 2 — classify each worksheet purpose."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from app.services.checklist_file_parse import ParsedWorkbook, SheetGrid
from app.services.checklist_recognition.column_interpreter import interpret_columns
from app.services.checklist_recognition.recognition_models import ClassifiedSheet
from app.services.checklist_recognition.rules import (
    RuleRegistry,
    classify_purpose_from_scores,
    default_registry,
)
from app.services.checklist_recognition.section_detector import (
    detect_rows,
    summarize_row_signals,
)


def classify_sheets(
    parsed: ParsedWorkbook,
    *,
    registry: Optional[RuleRegistry] = None,
) -> List[ClassifiedSheet]:
    reg = registry or default_registry()
    results: List[ClassifiedSheet] = []
    for sheet in parsed.sheets:
        classified = classify_sheet(sheet, registry=reg)
        results.append(classified)

    # Ensure exactly one preferred canonical when multiple candidates exist.
    canonicals = [s for s in results if s.purpose == "canonical"]
    if len(canonicals) > 1:
        canonicals.sort(key=lambda s: s.score, reverse=True)
        winner = canonicals[0]
        for sheet in results:
            if sheet.purpose == "canonical" and sheet.name != winner.name:
                sheet.purpose = "enrichment"
                sheet.reasons.append(
                    f"Secondary checklist candidate; preferred '{winner.name}' as canonical"
                )
                sheet.confidence = "medium"
    elif not canonicals and results:
        # Fall back to densest non-reference sheet
        candidates = [s for s in results if s.purpose != "reference"]
        if candidates:
            best = max(candidates, key=lambda s: (s.card_row_estimate, s.score))
            best.purpose = "canonical"
            best.reasons.append("Selected as densest usable sheet")
            best.confidence = "low" if best.confidence == "none" else best.confidence

    return results


def classify_sheet(
    sheet: SheetGrid,
    *,
    registry: Optional[RuleRegistry] = None,
) -> ClassifiedSheet:
    reg = registry or default_registry()
    rows = detect_rows(sheet)
    signals = summarize_row_signals(rows)
    meanings = interpret_columns(sheet)
    signals["header_score"] = sum(
        3 if m.confidence == "high" else 1 for m in meanings.values()
    )
    signals["has_headers"] = bool(meanings)
    signals["organized_by_subset_first"] = _subset_first_layout(sheet)
    card_estimate = int(signals.get("card_rows") or 0)
    # Rough duplicate ratio: identical first-cell among cards
    numbers = [
        (r.cells[0] or "").strip().lower()
        for r in rows
        if r.row_type == "card" and r.cells
    ]
    if numbers:
        unique = len(set(numbers))
        signals["duplicate_ratio"] = max(0.0, 1.0 - (unique / len(numbers)))
    else:
        signals["duplicate_ratio"] = 1.0

    canonical_score = 0.0
    enrichment_score = 0.0
    reference_score = 0.0
    reasons: List[str] = []
    for rule in reg.sheet_rules:
        score, rule_reasons = rule.score(name=sheet.name, signals=signals)
        if "canonical" in rule.name:
            canonical_score += score
        elif "enrichment" in rule.name:
            enrichment_score += score
        elif "reference" in rule.name:
            reference_score += score
        reasons.extend(rule_reasons)

    purpose, score, confidence = classify_purpose_from_scores(
        canonical_score=canonical_score,
        enrichment_score=enrichment_score,
        reference_score=reference_score,
    )

    sectioned = bool(signals.get("has_section_pattern"))
    header_score = int(signals.get("header_score") or 0)
    conventional = bool(signals.get("has_headers")) and header_score >= 5
    section_count = int(signals.get("section_count") or 0)

    # Strong header rows beat a single decorative title above a table.
    if conventional and section_count <= 1:
        strategy = "conventional_table"
        sectioned = False
    elif sectioned and card_estimate >= 10 and section_count >= 2:
        strategy = "sectioned_sheet"
        if purpose == "canonical":
            canonical_score += 15
            score += 15
            reasons.append("Section title + card row pattern detected")
    elif sectioned and card_estimate >= 10 and not conventional:
        strategy = "sectioned_sheet"
        if purpose == "canonical":
            canonical_score += 15
            score += 15
            reasons.append("Section title + card row pattern detected")
    elif conventional:
        strategy = "conventional_table"
    elif sectioned:
        strategy = "sectioned_sheet"
    else:
        strategy = None

    # Recompute purpose after strategy-adjusted scores when needed
    purpose, score, confidence = classify_purpose_from_scores(
        canonical_score=canonical_score,
        enrichment_score=enrichment_score,
        reference_score=reference_score,
    )

    return ClassifiedSheet(
        name=sheet.name,
        purpose=purpose,
        confidence=confidence,
        score=score,
        reasons=reasons,
        strategy=strategy,
        section_count=section_count if strategy == "sectioned_sheet" else section_count,
        card_row_estimate=card_estimate,
        header_score=header_score,
    )


def _subset_first_layout(sheet: SheetGrid) -> bool:
    """Teams-style sheets often put subset/name in column A before the number."""
    from app.services.checklist_file_parse import normalize_cell_value
    from app.services.checklist_file_analyze import _looks_like_card_number

    hits = 0
    samples = 0
    for row in sheet.rows[:80]:
        cells = [normalize_cell_value(c) for c in row[:4]]
        while len(cells) < 4:
            cells.append(None)
        a, b, c, d = cells
        if a and b and c and not _looks_like_card_number(a) and _looks_like_card_number(b):
            hits += 1
            samples += 1
        elif a and b and _looks_like_card_number(a):
            samples += 1
    return samples >= 8 and hits / samples >= 0.5
