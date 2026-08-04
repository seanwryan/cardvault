"""Types for hybrid master-list interpretation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from app.services.group_matching import XlsxGroupSummary


@dataclass
class InterpretedVariant:
    name: str
    serial_limit: Optional[int] = None
    one_of_one: bool = False
    variant_type: str = "parallel"
    odds_text: Optional[str] = None
    raw_line: Optional[str] = None
    source_line_start: Optional[int] = None
    source_line_end: Optional[int] = None


@dataclass
class InterpretedGroup:
    name: str
    category: str
    expected_card_count: Optional[int] = None
    has_standard: bool = True
    variant_section: Optional[str] = None
    variants: List[InterpretedVariant] = field(default_factory=list)
    card_number_examples: List[str] = field(default_factory=list)
    player_examples: List[str] = field(default_factory=list)
    source_line_start: Optional[int] = None
    source_line_end: Optional[int] = None
    source_lines: List[str] = field(default_factory=list)
    confidence: str = "high"  # high | medium | low
    source: str = "deterministic"  # deterministic | ai | merged
    sort_order: int = 0
    source_heading: Optional[str] = None
    range_metadata: List[Dict[str, Any]] = field(default_factory=list)
    eligibility_reason: Optional[str] = None


@dataclass
class MasterListSection:
    """A segmented span of the master list (usually one checklist group)."""

    section_id: str
    lines: List[str]
    line_start: int  # 1-based
    line_end: int  # 1-based
    ambiguous: bool = False
    ambiguous_reasons: List[str] = field(default_factory=list)
    neighboring_context_before: List[str] = field(default_factory=list)
    neighboring_context_after: List[str] = field(default_factory=list)
    deterministic_group: Optional[InterpretedGroup] = None
    hard_negative: bool = False
    classification: Optional[str] = None


@dataclass
class XlsxInterpretationContext:
    groups: Dict[str, XlsxGroupSummary] = field(default_factory=dict)
    set_name: Optional[str] = None
    year: Optional[str] = None
    manufacturer: Optional[str] = None


@dataclass
class GroupDebugReport:
    group_name: str
    source_lines: List[str] = field(default_factory=list)
    deterministic_result: Optional[Dict[str, Any]] = None
    ai_interpretation: Optional[Dict[str, Any]] = None
    validation_evidence: List[str] = field(default_factory=list)
    final_merged_result: Optional[Dict[str, Any]] = None
    confidence: str = "high"
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "group_name": self.group_name,
            "source_lines": list(self.source_lines),
            "deterministic_result": self.deterministic_result,
            "ai_interpretation": self.ai_interpretation,
            "validation_evidence": list(self.validation_evidence),
            "final_merged_result": self.final_merged_result,
            "confidence": self.confidence,
            "warnings": list(self.warnings),
        }


@dataclass
class InterpretationResult:
    groups: List[InterpretedGroup] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    debug_reports: List[GroupDebugReport] = field(default_factory=list)
    ambiguous_sections_sent: int = 0
    interpreter_mode: str = "deterministic"
    ai_used: bool = False
    ignored_diagnostics: List[Dict[str, Any]] = field(default_factory=list)
    discarded_candidates: List[Dict[str, Any]] = field(default_factory=list)

    def to_preview_meta(self) -> Dict[str, Any]:
        return {
            "interpreter_mode": self.interpreter_mode,
            "ai_used": self.ai_used,
            "ambiguous_sections_sent": self.ambiguous_sections_sent,
            "warnings": list(self.warnings),
            "debug_reports": [r.to_dict() for r in self.debug_reports],
            "ignored_diagnostics": list(self.ignored_diagnostics),
            "discarded_candidates": list(self.discarded_candidates),
            "ignored_line_count": len(self.ignored_diagnostics),
        }


def group_to_dict(group: InterpretedGroup) -> Dict[str, Any]:
    return {
        "name": group.name,
        "category": group.category,
        "expected_card_count": group.expected_card_count,
        "has_standard": group.has_standard,
        "variant_section": group.variant_section,
        "variants": [
            {
                "name": v.name,
                "serial_limit": v.serial_limit,
                "one_of_one": v.one_of_one,
                "variant_type": v.variant_type,
                "odds_text": v.odds_text,
                "raw_line": v.raw_line,
            }
            for v in group.variants
        ],
        "card_number_examples": list(group.card_number_examples),
        "player_examples": list(group.player_examples),
        "source_line_start": group.source_line_start,
        "source_line_end": group.source_line_end,
        "confidence": group.confidence,
        "source": group.source,
        "range_metadata": list(group.range_metadata),
        "eligibility_reason": group.eligibility_reason,
    }
