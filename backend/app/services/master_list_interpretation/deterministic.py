"""Deterministic master-list interpreter (no AI)."""

from __future__ import annotations

from typing import Sequence

from app.services.master_list_interpretation.base import MasterListInterpreter
from app.services.master_list_interpretation.convert import (
    parsed_group_to_interpreted,
    sections_from_parsed,
)
from app.services.master_list_interpretation.types import (
    GroupDebugReport,
    InterpretationResult,
    MasterListSection,
    XlsxInterpretationContext,
    group_to_dict,
)
from app.services.master_list_parse import parse_master_list


class DeterministicInterpreter(MasterListInterpreter):
    """Use the existing rule-based parser; never calls an AI provider."""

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
        result.warnings = list(dict.fromkeys([*parsed.warnings, *result.warnings]))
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
        del xlsx_context  # Structure already decided during XLSX-aware parse.
        groups = []
        reports: list[GroupDebugReport] = []
        warnings: list[str] = []

        for section in sections:
            # Never treat hard-negative leftover sections as groups.
            if section.hard_negative:
                continue
            group = section.deterministic_group
            if group is None and section.lines:
                parsed = parse_master_list("\n".join(section.lines))
                if parsed.groups:
                    group = parsed_group_to_interpreted(parsed.groups[0])
                    warnings.extend(parsed.warnings)
            if group is None:
                continue
            if section.ambiguous:
                group.confidence = "low"
                warnings.append(
                    f"Ambiguous section '{group.name}': "
                    + "; ".join(section.ambiguous_reasons or ["needs review"])
                )
            groups.append(group)
            reports.append(
                GroupDebugReport(
                    group_name=group.name,
                    source_lines=list(section.lines),
                    deterministic_result=group_to_dict(group),
                    ai_interpretation=None,
                    validation_evidence=["deterministic parse only"],
                    final_merged_result=group_to_dict(group),
                    confidence=group.confidence,
                    warnings=list(section.ambiguous_reasons),
                )
            )

        return InterpretationResult(
            groups=groups,
            warnings=warnings,
            debug_reports=reports,
            ambiguous_sections_sent=0,
            interpreter_mode="deterministic",
            ai_used=False,
        )
