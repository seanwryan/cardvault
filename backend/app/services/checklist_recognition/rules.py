"""Composable recognition rules — observations without giant if/else chains."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, List, Optional, Protocol, Sequence

from app.services.checklist_recognition.recognition_models import (
    ClassifiedSheet,
    Observation,
    RecognitionWorkbook,
)


class WorkbookRule(Protocol):
    name: str

    def apply(self, workbook: RecognitionWorkbook) -> List[Observation]:
        ...


class SheetRule(Protocol):
    name: str

    def score(self, *, name: str, signals: dict) -> tuple[float, List[str]]:
        ...


@dataclass
class SimpleWorkbookRule:
    name: str
    fn: Callable[[RecognitionWorkbook], List[Observation]]

    def apply(self, workbook: RecognitionWorkbook) -> List[Observation]:
        return self.fn(workbook)


@dataclass
class SimpleSheetRule:
    name: str
    fn: Callable[..., tuple[float, List[str]]]

    def score(self, *, name: str, signals: dict) -> tuple[float, List[str]]:
        return self.fn(name=name, signals=signals)


@dataclass
class RuleRegistry:
    workbook_rules: List[WorkbookRule] = field(default_factory=list)
    sheet_rules: List[SheetRule] = field(default_factory=list)

    def register_workbook(self, rule: WorkbookRule) -> None:
        self.workbook_rules.append(rule)

    def register_sheet(self, rule: SheetRule) -> None:
        self.sheet_rules.append(rule)


def default_registry() -> RuleRegistry:
    registry = RuleRegistry()

    def filename_hints(wb: RecognitionWorkbook) -> List[Observation]:
        out: List[Observation] = []
        hints = wb.filename_hints
        if hints.get("manufacturer"):
            out.append(
                Observation(
                    "filename_manufacturer",
                    f"Filename suggests manufacturer {hints['manufacturer']}",
                    "medium",
                )
            )
        if hints.get("sport"):
            out.append(
                Observation(
                    "filename_sport",
                    f"Filename suggests sport {hints['sport']}",
                    "medium",
                )
            )
        if hints.get("year"):
            out.append(
                Observation(
                    "filename_year",
                    f"Filename suggests year {hints['year']}",
                    "medium",
                )
            )
        return out

    registry.register_workbook(SimpleWorkbookRule("filename_hints", filename_hints))

    def canonical_name_signals(*, name: str, signals: dict) -> tuple[float, List[str]]:
        low = name.strip().lower()
        score = 0.0
        reasons: List[str] = []
        for token in ("full checklist", "complete checklist", "master checklist", "checklist"):
            if token == low or token in low:
                score += 40.0 if "full" in token or "complete" in token or "master" in token else 15.0
                reasons.append(f"Sheet name resembles a complete checklist ({token})")
                break
        if signals.get("section_count", 0) >= 3 and signals.get("card_rows", 0) >= 50:
            score += 25.0
            reasons.append("Many sections with dense card rows")
        if signals.get("card_rows", 0) >= 200:
            score += 20.0
            reasons.append("High unique card-row density")
        if signals.get("duplicate_ratio", 1.0) < 0.05 and signals.get("card_rows", 0) > 20:
            score += 8.0
            reasons.append("Low internal duplication")
        return score, reasons

    def enrichment_name_signals(*, name: str, signals: dict) -> tuple[float, List[str]]:
        low = name.strip().lower()
        score = 0.0
        reasons: List[str] = []
        for token in ("team", "teams", "by team", "odds", "checklist odds", "parallels", "base", "inserts", "autographs"):
            if low == token or low.startswith(token):
                # category sheets are enrichment; odds/reference handled separately
                if token in {"odds", "checklist odds"}:
                    return score, reasons
                score += 30.0
                reasons.append(f"Sheet name suggests enrichment/reference layout ({token})")
                break
        if signals.get("organized_by_subset_first"):
            score += 15.0
            reasons.append("Rows appear subset-first (team/reference style)")
        return score, reasons

    def reference_name_signals(*, name: str, signals: dict) -> tuple[float, List[str]]:
        low = name.strip().lower()
        score = 0.0
        reasons: List[str] = []
        for token in ("odds", "probability", "print run", "checklist odds", "ratios"):
            if token in low:
                score += 35.0
                reasons.append(f"Sheet name suggests reference/odds data ({token})")
                break
        return score, reasons

    registry.register_sheet(SimpleSheetRule("canonical_signals", canonical_name_signals))
    registry.register_sheet(SimpleSheetRule("enrichment_signals", enrichment_name_signals))
    registry.register_sheet(SimpleSheetRule("reference_signals", reference_name_signals))
    return registry


def classify_purpose_from_scores(
    *,
    canonical_score: float,
    enrichment_score: float,
    reference_score: float,
) -> tuple[str, float, Confidence]:
    best = max(canonical_score, enrichment_score, reference_score, 0.0)
    if best < 8:
        return "unknown", best, "low"
    if reference_score >= enrichment_score and reference_score >= canonical_score and reference_score >= 20:
        conf: Confidence = "high" if reference_score >= 30 else "medium"
        return "reference", reference_score, conf
    if enrichment_score > canonical_score and enrichment_score >= 20:
        conf = "high" if enrichment_score >= 35 else "medium"
        return "enrichment", enrichment_score, conf
    if canonical_score >= 25:
        conf = "high" if canonical_score >= 50 else "medium"
        return "canonical", canonical_score, conf
    if canonical_score >= enrichment_score:
        return "canonical", canonical_score, "low"
    return "enrichment", enrichment_score, "low"
