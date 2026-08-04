"""Stage 6 — build a canonical checklist from recognized sheets."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.services.checklist_classification import (
    classify_checklist_group,
    normalize_number,
    normalize_text,
)
from app.services.checklist_file_analyze import (
    AnalyzedCard,
    dedupe_cards,
    normalize_player_name,
    parse_conventional_sheet,
    parse_sectioned_sheet,
)
from app.services.checklist_file_parse import ParsedWorkbook, SheetGrid, normalize_cell_value
from app.services.checklist_recognition.metadata_inference import (
    apply_inference_to_mapping,
    display_labels_from_flags,
    infer_from_enrichment_sheet_name,
    infer_row_metadata,
)
from app.services.checklist_recognition.recognition_models import (
    CanonicalChecklist,
    ChecklistEntry,
    ClassifiedSheet,
    RecognitionWorkbook,
)


def build_canonical_checklist(
    parsed: ParsedWorkbook,
    *,
    workbook: RecognitionWorkbook,
    sheets: Sequence[ClassifiedSheet],
) -> Tuple[CanonicalChecklist, Dict[str, Any]]:
    """Return canonical checklist plus builder stats/warnings."""
    by_name = {s.name: s for s in sheets}
    canonical_meta = next((s for s in sheets if s.purpose == "canonical"), None)
    warnings: List[str] = []

    if canonical_meta is None:
        return CanonicalChecklist(detected_metadata=dict(workbook.filename_hints)), {
            "warnings": ["No canonical sheet recognized"],
            "skipped_note_count": 0,
            "skipped_blank_count": 0,
        }

    sheet = _sheet_by_name(parsed, canonical_meta.name)
    if sheet is None:
        return CanonicalChecklist(detected_metadata=dict(workbook.filename_hints)), {
            "warnings": [f"Canonical sheet '{canonical_meta.name}' missing"],
            "skipped_note_count": 0,
            "skipped_blank_count": 0,
        }

    if canonical_meta.strategy == "conventional_table":
        parsed_sheet = parse_conventional_sheet(sheet)
    elif canonical_meta.strategy == "sectioned_sheet" or (
        canonical_meta.section_count >= 2 and canonical_meta.card_row_estimate >= 10
    ):
        parsed_sheet = parse_sectioned_sheet(sheet)
    else:
        parsed_sheet = parse_conventional_sheet(sheet)
        if len(parsed_sheet["cards"]) < 5 and canonical_meta.section_count >= 2:
            parsed_sheet = parse_sectioned_sheet(sheet)

    cards: List[AnalyzedCard] = list(parsed_sheet["cards"])
    cards, duplicate_row_count = dedupe_cards(cards)

    # Enrichment: teams fill + category flag confirmation (never add rows)
    for classified in sheets:
        if classified.purpose != "enrichment":
            continue
        enrich_sheet = _sheet_by_name(parsed, classified.name)
        if enrich_sheet is None:
            continue
        low = classified.name.strip().lower()
        if "team" in low:
            filled, ambiguous, team_warnings = _apply_teams_enrichment(cards, enrich_sheet)
            warnings.extend(team_warnings)
        else:
            _apply_category_enrichment(cards, enrich_sheet, classified.name, warnings)

    entries: List[ChecklistEntry] = []
    for card in cards:
        column_values = {
            "rookie_card": card.rookie_raw,
            "autograph": card.autograph_raw,
            "memorabilia": card.memorabilia_raw,
            "print_run": card.print_run_raw,
            "notes": card.notes,
            "parallel": card.parallel,
            "variation": card.variation,
        }
        inferred = infer_row_metadata(
            card_number=card.card_number,
            player_name=card.player_name,
            team=card.team,
            subset=card.subset,
            parallel=card.parallel,
            variation=card.variation,
            notes=card.notes,
            source_section=card.source_section or card.subset,
            source_sheet=None,
            column_values=column_values,
        )
        enrichment_flags = (card.metadata or {}).get("enrichment_flags") or {}
        if enrichment_flags.get("autograph") and inferred.autograph is not True:
            inferred.set_field(
                "autograph", True, source="enrichment_sheet", confidence="medium"
            )
        if enrichment_flags.get("memorabilia") and inferred.memorabilia is not True:
            inferred.set_field(
                "memorabilia", True, source="enrichment_sheet", confidence="medium"
            )
        meta = apply_inference_to_mapping(inferred)
        if inferred.parallel_name and not card.parallel:
            card.parallel = inferred.parallel_name
        for warning in inferred.warnings:
            if warning not in warnings:
                warnings.append(warning)

        labels = display_labels_from_flags(
            rookie_card=bool(meta.get("rookie_card")),
            autograph=bool(meta.get("autograph")),
            memorabilia=bool(meta.get("memorabilia")),
            is_numbered=bool(meta.get("is_numbered")),
            serial_number_limit=meta.get("serial_number_limit"),
            print_run_text=meta.get("print_run_text"),
        )
        group = meta.get("checklist_group") or classify_checklist_group(
            subset=card.subset or None, parallel=card.parallel or None
        )
        entries.append(
            ChecklistEntry(
                card_number=card.card_number,
                player_name=card.player_name,
                team=card.team,
                subset=card.subset or None,
                parallel=card.parallel or None,
                variation=card.variation or None,
                checklist_group=group,
                insert_name=meta.get("insert_name"),
                variation_name=meta.get("variation_name"),
                card_type=meta.get("card_type"),
                rookie_card=bool(meta.get("rookie_card")),
                autograph=bool(meta.get("autograph")),
                memorabilia=bool(meta.get("memorabilia")),
                is_numbered=bool(meta.get("is_numbered")),
                serial_number_limit=meta.get("serial_number_limit"),
                print_run_text=meta.get("print_run_text"),
                notes=card.notes,
                display_labels=labels,
                metadata_evidence=meta.get("metadata_evidence"),
                metadata_confidence=meta.get("metadata_confidence"),
                source_sheet=card.sheet_name,
                source_section=card.source_section or card.subset or None,
                source_row=card.source_row,
                raw_source_values=card.raw or None,
                sport=workbook.likely_sport,
                year=workbook.filename_hints.get("year"),
                manufacturer=workbook.likely_manufacturer,
                brand=workbook.likely_release,
            )
        )

    counts = {"base": 0, "insert": 0, "parallel": 0, "other": 0, "autograph": 0}
    for entry in entries:
        group = entry.checklist_group or "other"
        counts[group] = counts.get(group, 0) + 1
        if entry.autograph:
            counts["autograph"] += 1

    checklist = CanonicalChecklist(
        entries=entries,
        detected_metadata=dict(workbook.filename_hints),
        counts_by_group=counts,
        duplicate_row_count=duplicate_row_count,
        skipped_note_count=int(parsed_sheet.get("skipped_note_count") or 0),
        skipped_blank_count=int(parsed_sheet.get("skipped_blank_count") or 0),
    )
    return checklist, {
        "warnings": warnings,
        "strategy": parsed_sheet.get("strategy"),
        "section_count": int(parsed_sheet.get("section_count") or canonical_meta.section_count),
    }


def _sheet_by_name(parsed: ParsedWorkbook, name: str) -> Optional[SheetGrid]:
    for sheet in parsed.sheets:
        if sheet.name == name:
            return sheet
    return None


def _apply_teams_enrichment(
    cards: List[AnalyzedCard], sheet: SheetGrid
) -> Tuple[int, int, List[str]]:
    team_cards: List[AnalyzedCard] = []
    conventional = parse_conventional_sheet(sheet)
    if conventional["cards"]:
        team_cards = conventional["cards"]
    else:
        for row in sheet.rows:
            cells = [normalize_cell_value(c) for c in row[:4]]
            while len(cells) < 4:
                cells.append(None)
            subset, number, player, team = cells
            player_n = normalize_player_name(player)
            if number and player_n:
                team_cards.append(
                    AnalyzedCard(
                        card_number=str(number),
                        player_name=player_n,
                        team=team,
                        subset=subset or "",
                        parallel="",
                        sheet_name=sheet.name,
                    )
                )
    index: Dict[Tuple[str, str, str], List[str]] = {}
    for card in team_cards:
        key = (
            normalize_text(card.subset),
            normalize_number(card.card_number),
            normalize_text(card.player_name),
        )
        if card.team:
            index.setdefault(key, [])
            if card.team not in index[key]:
                index[key].append(card.team)
    filled = 0
    ambiguous = 0
    for card in cards:
        if card.team:
            continue
        key = (
            normalize_text(card.subset),
            normalize_number(card.card_number),
            normalize_text(card.player_name),
        )
        teams = index.get(key) or []
        if len(teams) == 1:
            card.team = teams[0]
            filled += 1
        elif len(teams) > 1:
            ambiguous += 1
    warnings: List[str] = []
    if filled:
        warnings.append(f"Filled {filled} missing team value(s) from the Teams sheet.")
    if ambiguous:
        warnings.append(
            f"{ambiguous} card(s) matched multiple teams on the Teams sheet; left unchanged."
        )
    return filled, ambiguous, warnings


def _apply_category_enrichment(
    cards: List[AnalyzedCard],
    sheet: SheetGrid,
    sheet_name: str,
    warnings: List[str],
) -> None:
    flags = infer_from_enrichment_sheet_name(sheet_name)
    if not flags.evidence:
        return
    category = parse_sectioned_sheet(sheet)
    by_identity = {}
    by_np: Dict[Tuple[str, str], List[AnalyzedCard]] = {}
    for card in category["cards"]:
        key = (
            normalize_text(card.subset),
            normalize_number(card.card_number),
            normalize_text(card.player_name),
        )
        by_identity[key] = card
        np_key = (normalize_number(card.card_number), normalize_text(card.player_name))
        by_np.setdefault(np_key, []).append(card)
    confirmed = 0
    conflicts = 0
    for card in cards:
        key = (
            normalize_text(card.subset),
            normalize_number(card.card_number),
            normalize_text(card.player_name),
        )
        match = by_identity.get(key)
        if match is None:
            candidates = by_np.get(
                (normalize_number(card.card_number), normalize_text(card.player_name))
            ) or []
            if len(candidates) == 1:
                match = candidates[0]
            elif len(candidates) > 1:
                conflicts += 1
                continue
        if match is None:
            continue
        card.metadata.setdefault("enrichment_flags", {})
        for field_name, ev in flags.evidence.items():
            card.metadata["enrichment_flags"][field_name] = ev.value
            confirmed += 1
    if confirmed:
        # Keep as reason, not a user-facing warning.
        pass
    if conflicts:
        warnings.append(
            f"{conflicts} enrichment match(es) on '{sheet_name}' were ambiguous; left unchanged."
        )
