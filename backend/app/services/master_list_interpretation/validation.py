"""Validate AI master-list interpretations against XLSX evidence and source text."""

from __future__ import annotations

import re
from dataclasses import replace
from typing import List, Optional, Tuple

from app.services.group_matching import XlsxGroupSummary
from app.services.master_list_interpretation.types import (
    InterpretedGroup,
    InterpretedVariant,
    MasterListSection,
    XlsxInterpretationContext,
)
from app.services.master_list_parse import (
    HARD_NEGATIVE_KINDS,
    classify_line,
    normalize_group_name as _norm,
)


def _source_blob(section: MasterListSection, group: InterpretedGroup) -> str:
    parts = list(section.lines) + list(group.source_lines)
    parts.extend(section.neighboring_context_before)
    parts.extend(section.neighboring_context_after)
    return "\n".join(parts).casefold()


def _is_hard_negative_claim(name: str, section: MasterListSection) -> bool:
    classified = classify_line(name, 0)
    if classified.kind in HARD_NEGATIVE_KINDS:
        return True
    if len(section.lines) == 1:
        only = classify_line(section.lines[0], section.line_start)
        if only.kind in HARD_NEGATIVE_KINDS:
            return True
    return False


def _variant_supported_by_source(variant: InterpretedVariant, source: str) -> bool:
    name = (variant.name or "").strip()
    if not name:
        return False
    if name.casefold() == "standard":
        return True
    needle = name.casefold()
    if needle in source:
        return True
    if variant.raw_line and variant.raw_line.casefold() in source:
        return True
    tokens = [t for t in re.split(r"\s+", needle) if t]
    if len(tokens) >= 2 and " ".join(tokens[:2]) in source:
        return True
    return False


def _find_xlsx_match(
    group: InterpretedGroup,
    context: XlsxInterpretationContext,
) -> Optional[XlsxGroupSummary]:
    norm = _norm(group.name)
    for summary in context.groups.values():
        if _norm(summary.name) == norm:
            return summary
    for summary in context.groups.values():
        sn = _norm(summary.name)
        if norm in sn or sn in norm:
            if min(len(norm), len(sn)) >= 6:
                return summary
    return None


def validate_ai_group(
    ai_group: InterpretedGroup,
    section: MasterListSection,
    context: XlsxInterpretationContext,
) -> Tuple[Optional[InterpretedGroup], List[str], List[str]]:
    """Validate an AI group claim.

    Returns (accepted_group_or_None, evidence, rejection_warnings).
    Rejected unsupported claims; never invents checklist cards.
    """
    evidence: List[str] = []
    warnings: List[str] = []
    source = _source_blob(section, ai_group)

    if not (ai_group.name or "").strip():
        warnings.append("Rejected AI group with empty name")
        return None, evidence, warnings

    if _is_hard_negative_claim(ai_group.name, section):
        warnings.append(
            f"Rejected AI group '{ai_group.name}' — hard-negative line "
            "(odds/range/prose/shopping)"
        )
        return None, evidence, warnings

    det = section.deterministic_group
    name = ai_group.name.strip()
    if det and det.name and _norm(det.name) != _norm(name):
        if name.casefold() not in source and _norm(name) not in _norm(det.name):
            warnings.append(
                f"Rejected AI group rename '{name}' (deterministic '{det.name}'); "
                "keeping deterministic name"
            )
            name = det.name
            evidence.append(f"Kept deterministic group name '{det.name}'")

    xlsx = _find_xlsx_match(
        InterpretedGroup(name=name, category=ai_group.category or "insert"),
        context,
    )
    if xlsx is not None:
        evidence.append(f"XLSX group match: '{xlsx.name}' ({xlsx.card_count} cards)")
        if ai_group.expected_card_count is not None and xlsx.card_count:
            delta = abs(ai_group.expected_card_count - xlsx.card_count)
            if delta > max(5, int(xlsx.card_count * 0.25)):
                warnings.append(
                    f"Rejected AI card count {ai_group.expected_card_count} for '{name}' "
                    f"(XLSX has {xlsx.card_count})"
                )
                ai_group = replace(
                    ai_group,
                    expected_card_count=(
                        det.expected_card_count if det else xlsx.card_count
                    ),
                )
            else:
                evidence.append(
                    f"Card count within tolerance "
                    f"(AI={ai_group.expected_card_count}, XLSX={xlsx.card_count})"
                )

        if ai_group.card_number_examples and xlsx.card_numbers:
            overlap = sum(
                1
                for n in ai_group.card_number_examples
                if n.casefold() in xlsx.card_numbers
            )
            if overlap:
                evidence.append(f"Card-number overlap: {overlap}")
            elif len(ai_group.card_number_examples) >= 2:
                warnings.append(
                    f"AI card-number examples for '{name}' did not overlap XLSX; "
                    "examples ignored (XLSX remains authoritative for checklist cards)"
                )
                ai_group = replace(
                    ai_group,
                    card_number_examples=[],
                    player_examples=[],
                )

        if ai_group.player_examples and xlsx.players:
            player_hits = sum(
                1
                for p in ai_group.player_examples
                if p.casefold() in xlsx.players
            )
            if player_hits:
                evidence.append(f"Player overlap: {player_hits}")

    accepted_variants: List[InterpretedVariant] = []
    for variant in ai_group.variants:
        if _variant_supported_by_source(variant, source):
            accepted_variants.append(variant)
            evidence.append(f"Accepted AI variant '{variant.name}' (found in source)")
        else:
            warnings.append(
                f"Rejected unsupported AI variant '{variant.name}' for '{name}' "
                "(not found in source lines)"
            )

    safe_numbers: List[str] = []
    safe_players: List[str] = []
    if det:
        safe_numbers = list(det.card_number_examples)
        safe_players = list(det.player_examples)
    for number in ai_group.card_number_examples:
        if number.casefold() in source:
            if number not in safe_numbers:
                safe_numbers.append(number)
        else:
            warnings.append(
                f"Ignored AI card-number example '{number}' (not in source; "
                "XLSX is authoritative for checklist entries)"
            )

    category = ai_group.category or (det.category if det else "insert")
    has_standard = ai_group.has_standard
    variant_section = ai_group.variant_section or (det.variant_section if det else None)
    if variant_section == "version":
        has_standard = False

    if not accepted_variants and det and det.variants:
        accepted_variants = list(det.variants)
        evidence.append("Fell back to deterministic variants after AI rejections")

    confidence = ai_group.confidence or "medium"
    if warnings and not accepted_variants and not (det and det.variants):
        confidence = "low"
    elif warnings:
        confidence = "medium" if confidence == "high" else confidence

    merged = InterpretedGroup(
        name=name,
        category=category,
        expected_card_count=(
            ai_group.expected_card_count
            if ai_group.expected_card_count is not None
            else (det.expected_card_count if det else None)
        ),
        has_standard=has_standard,
        variant_section=variant_section,
        variants=accepted_variants,
        card_number_examples=safe_numbers,
        player_examples=safe_players,
        source_line_start=section.line_start,
        source_line_end=section.line_end,
        source_lines=list(section.lines),
        confidence=confidence,
        source="merged" if det else "ai",
        sort_order=det.sort_order if det else 0,
        source_heading=det.source_heading if det else name,
        range_metadata=list(det.range_metadata) if det else [],
        eligibility_reason=det.eligibility_reason if det else None,
    )
    return merged, evidence, warnings
