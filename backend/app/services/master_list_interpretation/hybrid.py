"""Hybrid deterministic + AI master-list interpreter."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from app.services.master_list_interpretation.ai import AIInterpreter
from app.services.master_list_interpretation.base import MasterListInterpreter
from app.services.master_list_interpretation.convert import (
    sections_from_parsed,
)
from app.services.master_list_interpretation.deterministic import DeterministicInterpreter
from app.services.master_list_interpretation.types import (
    GroupDebugReport,
    InterpretedGroup,
    InterpretationResult,
    MasterListSection,
    XlsxInterpretationContext,
    group_to_dict,
)
from app.services.master_list_interpretation.validation import validate_ai_group
from app.services.master_list_parse import parse_master_list


class HybridInterpreter(MasterListInterpreter):
    """Deterministic parse first; AI only for ambiguous sections; validate + merge."""

    def __init__(
        self,
        *,
        deterministic: Optional[DeterministicInterpreter] = None,
        ai: Optional[AIInterpreter] = None,
    ) -> None:
        self.deterministic = deterministic or DeterministicInterpreter()
        self.ai = ai

    def interpret_text(
        self,
        master_list_text: str,
        xlsx_context: XlsxInterpretationContext,
    ) -> InterpretationResult:
        xlsx_names = list(xlsx_context.groups.keys()) if xlsx_context.groups else []
        parsed = parse_master_list(
            master_list_text or "",
            xlsx_group_names=xlsx_names,
        )
        sections = sections_from_parsed(parsed)
        result = self.interpret_sections(sections, xlsx_context)
        for warning in parsed.warnings:
            if warning not in result.warnings:
                result.warnings.append(warning)
        result.ignored_diagnostics = list(parsed.ignored_diagnostics)
        result.discarded_candidates = [
            {
                "line_number": d.line_number,
                "raw_line": d.raw_line,
                "classification": d.classification,
                "rejection_reason": d.rejection_reason,
            }
            for d in parsed.discarded_candidates
        ]
        return result

    def interpret_sections(
        self,
        sections: Sequence[MasterListSection],
        xlsx_context: XlsxInterpretationContext,
    ) -> InterpretationResult:
        det_result = self.deterministic.interpret_sections(sections, xlsx_context)
        by_name: Dict[str, InterpretedGroup] = {
            g.name.casefold(): g for g in det_result.groups
        }
        reports: Dict[str, GroupDebugReport] = {
            r.group_name.casefold(): r for r in det_result.debug_reports
        }
        warnings: List[str] = list(det_result.warnings)

        # Only real ambiguous checklist groups — never hard-negative lines.
        ambiguous = [
            s
            for s in sections
            if s.ambiguous and not s.hard_negative and s.deterministic_group is not None
        ]
        ai_used = False
        ambiguous_sent = 0

        if ambiguous and self.ai and self.ai.available:
            ai_result = self.ai.interpret_sections(ambiguous, xlsx_context)
            ai_used = ai_result.ai_used
            ambiguous_sent = ai_result.ambiguous_sections_sent
            warnings.extend(ai_result.warnings)

            # Map AI groups back onto ambiguous sections by name / order
            remaining_ai = list(ai_result.groups)
            for section in ambiguous:
                candidate = None
                det = section.deterministic_group
                if det:
                    for idx, g in enumerate(remaining_ai):
                        if g.name.casefold() == det.name.casefold():
                            candidate = remaining_ai.pop(idx)
                            break
                if candidate is None and remaining_ai:
                    candidate = remaining_ai.pop(0)
                if candidate is None:
                    continue

                accepted, evidence, rejects = validate_ai_group(
                    candidate, section, xlsx_context
                )
                warnings.extend(rejects)
                key = (det.name if det else candidate.name).casefold()
                report = reports.get(key) or GroupDebugReport(
                    group_name=det.name if det else candidate.name,
                    source_lines=list(section.lines),
                    deterministic_result=(
                        group_to_dict(det) if det else None
                    ),
                )
                report.ai_interpretation = group_to_dict(candidate)
                report.validation_evidence = list(evidence)
                report.warnings.extend(rejects)

                if accepted is not None:
                    # Merge: prefer validated AI variants when they add value,
                    # else keep deterministic.
                    merged = _merge_groups(det, accepted)
                    by_name[merged.name.casefold()] = merged
                    report.final_merged_result = group_to_dict(merged)
                    report.confidence = merged.confidence
                    reports[merged.name.casefold()] = report
                else:
                    report.final_merged_result = (
                        group_to_dict(det) if det else None
                    )
                    report.confidence = det.confidence if det else "low"
                    reports[key] = report
        elif ambiguous:
            warnings.append(
                "Ambiguous master-list sections found, but no AI provider is "
                "configured; using deterministic parsing and review warnings."
            )
            for section in ambiguous:
                det = section.deterministic_group
                if not det:
                    continue
                key = det.name.casefold()
                report = reports.get(key)
                if report:
                    report.warnings.append("AI skipped — provider not configured")
                    report.validation_evidence.append(
                        "Retained deterministic result without AI assist"
                    )

        groups = list(by_name.values())
        groups.sort(key=lambda g: g.sort_order)
        return InterpretationResult(
            groups=groups,
            warnings=warnings,
            debug_reports=list(reports.values()),
            ambiguous_sections_sent=ambiguous_sent,
            interpreter_mode="hybrid",
            ai_used=ai_used,
            ignored_diagnostics=list(det_result.ignored_diagnostics),
            discarded_candidates=list(det_result.discarded_candidates),
        )


def _merge_groups(
    deterministic: Optional[InterpretedGroup],
    validated_ai: InterpretedGroup,
) -> InterpretedGroup:
    if deterministic is None:
        validated_ai.source = "ai"
        return validated_ai

    # Start from deterministic (authoritative structure when confident)
    merged = InterpretedGroup(
        name=deterministic.name,
        category=validated_ai.category or deterministic.category,
        expected_card_count=(
            validated_ai.expected_card_count
            if validated_ai.expected_card_count is not None
            else deterministic.expected_card_count
        ),
        has_standard=validated_ai.has_standard
        if validated_ai.variant_section == "version"
        or deterministic.variant_section == "version"
        else (
            validated_ai.has_standard
            if validated_ai.variants
            else deterministic.has_standard
        ),
        variant_section=validated_ai.variant_section or deterministic.variant_section,
        variants=(
            validated_ai.variants
            if len(validated_ai.variants) >= len(deterministic.variants)
            else deterministic.variants
        ),
        card_number_examples=deterministic.card_number_examples
        or validated_ai.card_number_examples,
        player_examples=deterministic.player_examples or validated_ai.player_examples,
        source_line_start=deterministic.source_line_start,
        source_line_end=deterministic.source_line_end,
        source_lines=list(deterministic.source_lines),
        confidence=(
            "high"
            if deterministic.confidence == "high"
            and validated_ai.confidence in {"high", "medium"}
            and not deterministic.confidence == "low"
            else validated_ai.confidence
            if deterministic.confidence == "low"
            else deterministic.confidence
        ),
        source="merged",
        sort_order=deterministic.sort_order,
        source_heading=deterministic.source_heading,
    )
    # Versions never get Standard
    if merged.variant_section == "version":
        merged.has_standard = False
    # If deterministic was ambiguous/low but AI filled variants, raise confidence
    if deterministic.confidence == "low" and merged.variants:
        merged.confidence = "medium"
    return merged
