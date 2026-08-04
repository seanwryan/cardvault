"""Recognition Engine data models — workbook observations to canonical checklist."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


Confidence = str  # high | medium | low | none


@dataclass
class Observation:
    code: str
    detail: str
    confidence: Confidence = "medium"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RecognitionWorkbook:
    file_name: str
    workbook_title: Optional[str] = None
    sheet_count: int = 0
    sheet_names: List[str] = field(default_factory=list)
    filename_hints: Dict[str, Optional[str]] = field(default_factory=dict)
    likely_sport: Optional[str] = None
    likely_manufacturer: Optional[str] = None
    likely_release: Optional[str] = None
    workbook_language: str = "en"
    candidate_canonical_sheets: List[str] = field(default_factory=list)
    candidate_enrichment_sheets: List[str] = field(default_factory=list)
    observations: List[Observation] = field(default_factory=list)


@dataclass
class ClassifiedSheet:
    name: str
    purpose: str  # canonical | enrichment | reference | summary | unknown
    confidence: Confidence
    score: float = 0.0
    reasons: List[str] = field(default_factory=list)
    strategy: Optional[str] = None  # sectioned_sheet | conventional_table | None
    section_count: int = 0
    card_row_estimate: int = 0
    header_score: int = 0


@dataclass
class ClassifiedRow:
    row_index: int
    row_type: str  # card | section_title | header | count_label | note | blank | unknown
    confidence: Confidence
    cells: List[Optional[str]] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)


@dataclass
class ColumnMeaning:
    field: str  # card_number | player | team | ...
    source_header: Optional[str]
    confidence: Confidence
    reasons: List[str] = field(default_factory=list)


@dataclass
class ChecklistEntry:
    """Canonical checklist identity — no workbook concepts."""

    card_number: str
    player_name: str
    team: Optional[str] = None
    subset: Optional[str] = None
    parallel: Optional[str] = None
    variation: Optional[str] = None
    checklist_group: Optional[str] = None
    insert_name: Optional[str] = None
    variation_name: Optional[str] = None
    card_type: Optional[str] = None
    rookie_card: bool = False
    autograph: bool = False
    memorabilia: bool = False
    is_numbered: bool = False
    serial_number_limit: Optional[int] = None
    print_run_text: Optional[str] = None
    notes: Optional[str] = None
    display_labels: List[str] = field(default_factory=list)
    metadata_evidence: Optional[str] = None
    metadata_confidence: Optional[str] = None
    # Provenance retained for reanalysis / debugging (not workbook layout)
    source_sheet: Optional[str] = None
    source_section: Optional[str] = None
    source_row: Optional[int] = None
    raw_source_values: Optional[Dict[str, Any]] = None
    sport: Optional[str] = None
    year: Optional[str] = None
    manufacturer: Optional[str] = None
    brand: Optional[str] = None

    def to_prepared_row(self) -> Dict[str, Any]:
        from app.services.checklist_classification import classification_fields

        fields = classification_fields(
            card_number=self.card_number,
            player_name=self.player_name,
            team=self.team,
            subset=self.subset or "",
            parallel=self.parallel or "",
        )
        if self.checklist_group:
            fields["checklist_group"] = self.checklist_group
        if self.subset:
            fields["subset_name"] = self.subset
        if self.parallel:
            fields["parallel_name"] = self.parallel
        return {
            "card_number": self.card_number,
            "player_name": self.player_name,
            "team": self.team,
            "subset": self.subset or "",
            "parallel": self.parallel or "",
            "variation": self.variation or "",
            "notes": self.notes,
            "image_url": None,
            "source_record_id": None,
            "sport": self.sport,
            "year": self.year,
            "manufacturer": self.manufacturer,
            "brand": self.brand,
            "sheet_name": self.source_sheet,
            "source_sheet": self.source_sheet,
            "source_section": self.source_section or self.subset,
            "source_row": self.source_row,
            "raw_source_values": self.raw_source_values,
            "display_labels": list(self.display_labels),
            "identity": None,
            "insert_name": self.insert_name,
            "variation_name": self.variation_name,
            "card_type": self.card_type,
            "rookie_card": self.rookie_card,
            "autograph": self.autograph,
            "memorabilia": self.memorabilia,
            "is_numbered": self.is_numbered,
            "serial_number_limit": self.serial_number_limit,
            "print_run_text": self.print_run_text,
            "metadata_evidence": self.metadata_evidence,
            "metadata_confidence": self.metadata_confidence,
            **fields,
        }


@dataclass
class CanonicalChecklist:
    entries: List[ChecklistEntry] = field(default_factory=list)
    detected_metadata: Dict[str, Optional[str]] = field(default_factory=dict)
    counts_by_group: Dict[str, int] = field(default_factory=dict)
    duplicate_row_count: int = 0
    skipped_note_count: int = 0
    skipped_blank_count: int = 0


@dataclass
class PatternFingerprint:
    """Anonymous layout fingerprint — never stores card contents."""

    signature: str
    sheet_purposes: Dict[str, str] = field(default_factory=dict)
    strategy: Optional[str] = None
    section_spacing_hint: Optional[str] = None
    column_order: List[str] = field(default_factory=list)
    row_density_bucket: Optional[str] = None
    section_count_bucket: Optional[str] = None
    match_count: int = 1
    label: Optional[str] = None  # optional human label, not a required match key


@dataclass
class RecognitionReport:
    overall_confidence: Confidence
    recognized_workbook_type: Optional[str] = None
    recognized_sheets: List[Dict[str, Any]] = field(default_factory=list)
    recognized_sections: int = 0
    recognized_columns: Dict[str, Optional[str]] = field(default_factory=dict)
    metadata_inferred: Dict[str, int] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)
    pattern_match: Optional[str] = None
    requires_user_input: bool = True
    specific_questions: List[str] = field(default_factory=list)

    def to_public_dict(self) -> Dict[str, Any]:
        """Compact user-facing recognition details (no raw internals)."""
        return {
            "overall_confidence": self.overall_confidence,
            "recognized_workbook_type": self.recognized_workbook_type,
            "canonical_sheets": [
                s["name"] for s in self.recognized_sheets if s.get("purpose") == "canonical"
            ],
            "enrichment_sheets": [
                s["name"] for s in self.recognized_sheets if s.get("purpose") == "enrichment"
            ],
            "section_count": self.recognized_sections,
            "warnings": list(self.warnings),
            "recommendations": list(self.recommendations),
            "pattern_match": self.pattern_match,
        }


@dataclass
class RecognitionResult:
    workbook: RecognitionWorkbook
    sheets: List[ClassifiedSheet]
    checklist: CanonicalChecklist
    report: RecognitionReport
    inferred_mapping: Dict[str, Optional[str]] = field(default_factory=dict)
    recommended_import_strategy: str = "conventional_table"
    pattern_fingerprint: Optional[PatternFingerprint] = None

    def to_legacy_analysis(self) -> Dict[str, Any]:
        """Backward-compatible shape for existing import + UI."""
        canonical = next(
            (s for s in self.sheets if s.purpose == "canonical"),
            self.sheets[0] if self.sheets else None,
        )
        enrichment = [s.name for s in self.sheets if s.purpose == "enrichment"]
        prepared_rows = [e.to_prepared_row() for e in self.checklist.entries]
        sample_cards = [
            {
                "card_number": e.card_number,
                "player_name": e.player_name,
                "team": e.team,
                "subset": e.subset,
                "group": e.checklist_group,
                "labels": list(e.display_labels),
            }
            for e in self.checklist.entries[:8]
        ]
        return {
            "recommended_import_strategy": self.recommended_import_strategy,
            "confidence": self.report.overall_confidence,
            "confidence_reasons": list(self.report.reasons),
            "recommended_sheets": [canonical.name] if canonical else [],
            "canonical_sheet": canonical.name if canonical else None,
            "enrichment_sheets": enrichment,
            "teams_enrichment_used": any(
                "team" in s.name.lower() for s in self.sheets if s.purpose == "enrichment"
            ),
            "inferred_mapping": dict(self.inferred_mapping),
            "inferred_section_structure": {
                "section_count": self.report.recognized_sections,
                "strategy": self.recommended_import_strategy,
            },
            "detected_metadata": dict(self.checklist.detected_metadata),
            "counts_by_group": dict(self.checklist.counts_by_group),
            "unique_row_count": len(self.checklist.entries),
            "duplicate_row_count": self.checklist.duplicate_row_count,
            "skipped_note_count": self.checklist.skipped_note_count,
            "skipped_blank_count": self.checklist.skipped_blank_count,
            "warnings": list(self.report.warnings),
            "requires_user_input": self.report.requires_user_input,
            "specific_questions": list(self.report.specific_questions),
            "sample_cards": sample_cards,
            "prepared_rows": prepared_rows,
            "sheet_names": list(self.workbook.sheet_names),
            "recognition_report": self.report.to_public_dict(),
            "recognized_workbook_type": self.report.recognized_workbook_type,
        }
