"""Convert between interpretation types and ParsedMasterList."""

from __future__ import annotations

from typing import List

from app.services.master_list_parse import (
    ParsedCardRow,
    ParsedMasterGroup,
    ParsedMasterList,
    ParsedVariantLine,
)
from app.services.master_list_interpretation.types import (
    InterpretedGroup,
    InterpretedVariant,
    InterpretationResult,
    MasterListSection,
)


def parsed_group_to_interpreted(group: ParsedMasterGroup) -> InterpretedGroup:
    return InterpretedGroup(
        name=group.name,
        category=group.category,
        expected_card_count=group.expected_card_count,
        has_standard=group.has_standard,
        variant_section=group.variant_section,
        variants=[
            InterpretedVariant(
                name=v.name,
                serial_limit=v.serial_limit,
                one_of_one=v.one_of_one,
                variant_type=v.variant_type,
                odds_text=v.odds_text,
                raw_line=v.raw_line,
            )
            for v in group.variants
        ],
        card_number_examples=[r.card_number for r in group.card_rows[:12]],
        player_examples=[r.player_name for r in group.card_rows[:12]],
        source_line_start=group.source_line_start,
        source_line_end=group.source_line_end,
        source_lines=list(group.source_lines),
        confidence="low" if group.ambiguous else "high",
        source="deterministic",
        sort_order=group.sort_order,
        source_heading=group.source_heading,
        range_metadata=[
            {
                "range_label": r.range_label,
                "range_start": r.range_start,
                "range_end": r.range_end,
                "raw_range_line": r.raw_range_line,
                "line_number": r.line_number,
            }
            for r in group.range_metadata
        ],
        eligibility_reason=group.eligibility_reason,
    )


def interpreted_to_parsed_group(group: InterpretedGroup) -> ParsedMasterGroup:
    card_rows: List[ParsedCardRow] = []
    for number, player in zip(group.card_number_examples, group.player_examples):
        card_rows.append(
            ParsedCardRow(
                card_number=number,
                player_name=player,
                team=None,
                raw_line=f"{number} {player}",
            )
        )
    # Prefer examples even when player list is shorter
    if len(group.card_number_examples) > len(card_rows):
        for number in group.card_number_examples[len(card_rows) :]:
            card_rows.append(
                ParsedCardRow(
                    card_number=number,
                    player_name="Unknown",
                    team=None,
                    raw_line=number,
                )
            )
    return ParsedMasterGroup(
        name=group.name,
        category=group.category,
        expected_card_count=group.expected_card_count,
        variant_section=group.variant_section,
        variants=[
            ParsedVariantLine(
                name=v.name,
                serial_limit=v.serial_limit,
                one_of_one=v.one_of_one,
                odds_text=v.odds_text,
                raw_line=v.raw_line or v.name,
                sort_order=idx,
                variant_type=v.variant_type,
            )
            for idx, v in enumerate(group.variants)
        ],
        card_rows=card_rows,
        sort_order=group.sort_order,
        has_standard=group.has_standard,
        source_heading=group.source_heading,
        source_line_start=group.source_line_start,
        source_line_end=group.source_line_end,
        source_lines=list(group.source_lines),
        ambiguous=group.confidence == "low",
        ambiguous_reasons=[],
    )


def interpretation_to_parsed_master_list(
    result: InterpretationResult,
) -> ParsedMasterList:
    return ParsedMasterList(
        groups=[interpreted_to_parsed_group(g) for g in result.groups],
        warnings=list(result.warnings),
        category_count=len({g.category for g in result.groups}),
    )


def sections_from_parsed(
    parsed: ParsedMasterList,
    *,
    context_lines: int = 3,
) -> List[MasterListSection]:
    """Build MasterListSection spans from a deterministic parse."""
    raw = parsed.raw_lines or []
    sections: List[MasterListSection] = []
    for idx, group in enumerate(parsed.groups):
        start = group.source_line_start or 1
        end = group.source_line_end or start
        before_start = max(0, start - 1 - context_lines)
        after_end = min(len(raw), end + context_lines)
        section = MasterListSection(
            section_id=f"group-{idx}-{group.name}",
            lines=list(group.source_lines)
            or raw[start - 1 : end],
            line_start=start,
            line_end=end,
            ambiguous=bool(group.ambiguous),
            ambiguous_reasons=list(group.ambiguous_reasons),
            neighboring_context_before=raw[before_start : start - 1],
            neighboring_context_after=raw[end:after_end],
            deterministic_group=parsed_group_to_interpreted(group),
        )
        sections.append(section)
    return sections
