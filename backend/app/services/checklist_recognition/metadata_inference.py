"""Centralized checklist metadata inference from columns, sections, and notes.

Rules are conservative: prefer leaving flags unset over over-classifying.
Never infer rookie status from player identity or external roster knowledge.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from app.services.checklist_classification import (
    classification_fields,
    classify_checklist_group,
    normalize_number,
    normalize_text,
)

Confidence = str  # "high" | "medium" | "low" | "none"


@dataclass
class FieldEvidence:
    value: Any
    source: str
    confidence: Confidence
    detail: Optional[str] = None
    warning: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class InferredMetadata:
    checklist_group: Optional[str] = None
    subset_name: Optional[str] = None
    insert_name: Optional[str] = None
    parallel_name: Optional[str] = None
    variation_name: Optional[str] = None
    card_type: Optional[str] = None
    rookie_card: Optional[bool] = None
    autograph: Optional[bool] = None
    memorabilia: Optional[bool] = None
    is_numbered: Optional[bool] = None
    serial_number_limit: Optional[int] = None
    print_run_text: Optional[str] = None
    evidence: Dict[str, FieldEvidence] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)

    def set_field(
        self,
        name: str,
        value: Any,
        *,
        source: str,
        confidence: Confidence,
        detail: Optional[str] = None,
        warning: Optional[str] = None,
        overwrite: bool = False,
    ) -> None:
        existing = self.evidence.get(name)
        if existing and not overwrite:
            # Prefer higher confidence; do not replace high with lower.
            rank = {"high": 3, "medium": 2, "low": 1, "none": 0}
            if rank.get(confidence, 0) < rank.get(existing.confidence, 0):
                return
            if (
                rank.get(confidence, 0) == rank.get(existing.confidence, 0)
                and existing.value is not None
                and existing.value != value
            ):
                self.warnings.append(
                    f"Conflict on {name}: kept {existing.value!r} from {existing.source}; "
                    f"also saw {value!r} from {source}."
                )
                return
        self.evidence[name] = FieldEvidence(
            value=value,
            source=source,
            confidence=confidence,
            detail=detail,
            warning=warning,
        )
        setattr(self, name, value)
        if warning:
            self.warnings.append(warning)


# --- Section / text heuristics -------------------------------------------------

# Strong: every subject in the section is expected to be a rookie card.
ROOKIE_SECTION_STRONG = (
    re.compile(r"\bbase(\s+set)?\s*[-–—:]\s*rookies?\b", re.I),
    re.compile(r"^rookies?$", re.I),
    re.compile(r"\brookie\s+signatures?\b", re.I),
    re.compile(r"\brookie\s+autos?\b", re.I),
    re.compile(r"\brookie\s+autographs?\b", re.I),
    re.compile(r"\brookie\s+first\s+signs?\b", re.I),
    re.compile(r"\brookie\s+duals?\b", re.I),
    re.compile(r"\brookie\s+triples?\b", re.I),
    re.compile(r"\bhoops\s+rookie\b", re.I),
)

# Thematic / retrospective — do not auto-mark subjects as rookies.
ROOKIE_SECTION_AMBIGUOUS = (
    re.compile(r"\brookie\s+remembrance\b", re.I),
    re.compile(r"\brookie\s+special\b", re.I),
    re.compile(r"\brookie\s+moments?\b", re.I),
    re.compile(r"\bthrowback\s+rookies?\b", re.I),
    re.compile(r"\brookie\s+rewind\b", re.I),
    re.compile(r"\blegendary\s+rookies?\b", re.I),
)

AUTOGRAPH_SECTION = (
    re.compile(r"\bautographs?\b", re.I),
    re.compile(r"\bsignatures?\b", re.I),
    re.compile(r"\bauto\b", re.I),
    re.compile(r"\bsigns?\b", re.I),
    re.compile(r"\bsigned\b", re.I),
)

MEMORABILIA_SECTION = (
    re.compile(r"\bmemorabilia\b", re.I),
    re.compile(r"\brelics?\b", re.I),
    re.compile(r"\bpatches?\b", re.I),
    re.compile(r"\bjerseys?\b", re.I),
    re.compile(r"\brise\s*n\s*shine\b", re.I),
)

# Parallel + numbering in a title like "Red /99" or "Gold #/25"
PARALLEL_NUMBERED_RE = re.compile(
    r"^(?P<name>.+?)\s*(?:#?\s*/\s*(?P<limit>\d+)|numbered\s+to\s+(?P<limit2>\d+))\s*$",
    re.I,
)

# Standalone print-run markers — not card numbers like H-99.
PRINT_RUN_PATTERNS = (
    re.compile(r"(?<![A-Za-z0-9])/(?P<limit>\d+)\b"),
    re.compile(r"#\s*/\s*(?P<limit>\d+)\b"),
    re.compile(r"\bnumbered\s+to\s+(?P<limit>\d+)\b", re.I),
    re.compile(r"\bone[\s-]?of[\s-]?one\b", re.I),
    re.compile(r"(?<![A-Za-z0-9])1\s*/\s*1(?!\d)"),
)

TRUTHY_MARKERS = frozenset(
    {
        "y",
        "yes",
        "true",
        "1",
        "x",
        "rc",
        "rookie",
        "rookie card",
        "auto",
        "autograph",
        "autographed",
        "signed",
        "mem",
        "memorabilia",
        "relic",
        "patch",
        "jersey",
    }
)


def _any_match(patterns: Sequence[re.Pattern[str]], text: str) -> bool:
    return any(p.search(text) for p in patterns)


def parse_boolean_marker(value: Optional[str]) -> Optional[bool]:
    if value is None:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    if text in {"n", "no", "false", "0"}:
        return False
    if text in TRUTHY_MARKERS or text.startswith("rc"):
        return True
    return None


def parse_print_run(text: Optional[str]) -> Optional[Dict[str, Any]]:
    """Parse print-run / serial limit from parallel, notes, or section fragments.

    Intentionally ignores bare card numbers such as H-99.
    """
    if not text:
        return None
    raw = str(text).strip()
    if not raw:
        return None

    # Card-number shaped values must not be treated as print runs.
    if re.fullmatch(r"[A-Za-z]+\d+", raw) or re.fullmatch(r"[A-Za-z]+-\d+", raw):
        return None

    for pattern in PRINT_RUN_PATTERNS:
        m = pattern.search(raw)
        if not m:
            continue
        if "limit" in m.groupdict() and m.groupdict().get("limit"):
            limit = int(m.group("limit"))
            return {
                "is_numbered": True,
                "serial_number_limit": limit,
                "print_run_text": f"/{limit}",
            }
        # one-of-one / 1/1
        return {
            "is_numbered": True,
            "serial_number_limit": 1,
            "print_run_text": "1/1",
        }
    return None


def infer_from_section_title(section: Optional[str]) -> InferredMetadata:
    result = InferredMetadata()
    title = (section or "").strip()
    if not title:
        return result

    # Parallel numbered titles: "Red /99"
    pn = PARALLEL_NUMBERED_RE.match(title)
    if pn:
        name = (pn.group("name") or "").strip(" -–—/")
        limit = pn.group("limit") or pn.group("limit2")
        if name:
            result.set_field(
                "parallel_name",
                name,
                source="section_title",
                confidence="high",
                detail=title,
            )
        if limit:
            result.set_field(
                "is_numbered",
                True,
                source="section_title",
                confidence="high",
                detail=title,
            )
            result.set_field(
                "serial_number_limit",
                int(limit),
                source="section_title",
                confidence="high",
                detail=title,
            )
            result.set_field(
                "print_run_text",
                f"/{int(limit)}",
                source="section_title",
                confidence="high",
                detail=title,
            )

    group = classify_checklist_group(subset=title, parallel=result.parallel_name)
    result.set_field(
        "checklist_group",
        group,
        source="section_title",
        confidence="high",
        detail=title,
    )
    result.set_field(
        "subset_name",
        title if group != "parallel" or not result.parallel_name else title,
        source="section_title",
        confidence="high",
        detail=title,
    )
    if group == "insert":
        result.set_field(
            "insert_name",
            title,
            source="section_title",
            confidence="medium",
            detail=title,
        )
        result.set_field(
            "card_type",
            "insert",
            source="section_title",
            confidence="medium",
            detail=title,
        )

    # Rookie: strong vs ambiguous
    if _any_match(ROOKIE_SECTION_AMBIGUOUS, title):
        result.set_field(
            "rookie_card",
            None,
            source="section_title_ambiguous",
            confidence="none",
            detail=title,
            warning=(
                f"Section '{title}' looks rookie-themed but may include non-rookies; "
                "left unset."
            ),
            overwrite=True,
        )
        # Clear the None assignment into evidence but keep flag unset
        result.rookie_card = None
    elif _any_match(ROOKIE_SECTION_STRONG, title):
        result.set_field(
            "rookie_card",
            True,
            source="section_title",
            confidence="high",
            detail=title,
        )

    if _any_match(AUTOGRAPH_SECTION, title):
        result.set_field(
            "autograph",
            True,
            source="section_title",
            confidence="high",
            detail=title,
        )
        result.set_field(
            "card_type",
            "autograph",
            source="section_title",
            confidence="medium",
            detail=title,
        )

    if _any_match(MEMORABILIA_SECTION, title):
        result.set_field(
            "memorabilia",
            True,
            source="section_title",
            confidence="high",
            detail=title,
        )
        result.set_field(
            "card_type",
            "memorabilia",
            source="section_title",
            confidence="medium",
            detail=title,
        )

    return result


def infer_from_column_values(
    *,
    rookie_raw: Optional[str] = None,
    autograph_raw: Optional[str] = None,
    memorabilia_raw: Optional[str] = None,
    parallel_raw: Optional[str] = None,
    variation_raw: Optional[str] = None,
    notes_raw: Optional[str] = None,
    print_run_raw: Optional[str] = None,
    card_number: Optional[str] = None,
) -> InferredMetadata:
    result = InferredMetadata()

    rook = parse_boolean_marker(rookie_raw)
    if rook is True:
        result.set_field(
            "rookie_card",
            True,
            source="explicit_column",
            confidence="high",
            detail=str(rookie_raw),
        )
    elif rook is False:
        result.set_field(
            "rookie_card",
            False,
            source="explicit_column",
            confidence="high",
            detail=str(rookie_raw),
        )

    auto = parse_boolean_marker(autograph_raw)
    if auto is True:
        result.set_field(
            "autograph",
            True,
            source="explicit_column",
            confidence="high",
            detail=str(autograph_raw),
        )

    mem = parse_boolean_marker(memorabilia_raw)
    if mem is True:
        result.set_field(
            "memorabilia",
            True,
            source="explicit_column",
            confidence="high",
            detail=str(memorabilia_raw),
        )

    if parallel_raw and str(parallel_raw).strip():
        text = str(parallel_raw).strip()
        pn = PARALLEL_NUMBERED_RE.match(text)
        if pn and (pn.group("name") or "").strip():
            result.set_field(
                "parallel_name",
                pn.group("name").strip(" -–—/"),
                source="explicit_column",
                confidence="high",
                detail=text,
            )
        else:
            result.set_field(
                "parallel_name",
                text,
                source="explicit_column",
                confidence="high",
                detail=text,
            )
        run = parse_print_run(text)
        if run:
            for key, value in run.items():
                result.set_field(
                    key,
                    value,
                    source="explicit_column",
                    confidence="high",
                    detail=text,
                )

    if variation_raw and str(variation_raw).strip():
        result.set_field(
            "variation_name",
            str(variation_raw).strip(),
            source="explicit_column",
            confidence="high",
            detail=str(variation_raw),
        )

    for blob, source in (
        (notes_raw, "notes"),
        (print_run_raw, "explicit_column"),
    ):
        if not blob:
            continue
        # Explicit RC marker inside notes / free text
        if re.search(r"(?<![A-Za-z])RC(?![A-Za-z])", str(blob)) or re.search(
            r"\brookie\b", str(blob), re.I
        ):
            if "rookie_card" not in result.evidence:
                result.set_field(
                    "rookie_card",
                    True,
                    source="card_marker" if source == "notes" else source,
                    confidence="medium",
                    detail=str(blob)[:120],
                )
        run = parse_print_run(str(blob))
        if run:
            # Guard: if the only digits match the card number, skip.
            number = normalize_number(card_number)
            if run.get("serial_number_limit") and number.endswith(
                str(run["serial_number_limit"])
            ):
                # H-99 style already excluded in parse_print_run; extra guard for "#99"
                if re.fullmatch(r"#?\d+", str(blob).strip()):
                    continue
            for key, value in run.items():
                result.set_field(
                    key,
                    value,
                    source=source,
                    confidence="medium",
                    detail=str(blob)[:120],
                )

    return result


def infer_from_enrichment_sheet_name(sheet_name: Optional[str]) -> InferredMetadata:
    result = InferredMetadata()
    name = (sheet_name or "").strip()
    if not name:
        return result
    low = name.lower()
    if low in {"autographs", "autos", "signatures"} or "autograph" in low:
        result.set_field(
            "autograph",
            True,
            source="enrichment_sheet",
            confidence="medium",
            detail=name,
        )
    if low in {"inserts", "insert"} or "memorabilia" in low:
        if "memorabilia" in low or "relic" in low:
            result.set_field(
                "memorabilia",
                True,
                source="enrichment_sheet",
                confidence="medium",
                detail=name,
            )
        else:
            result.set_field(
                "checklist_group",
                "insert",
                source="enrichment_sheet",
                confidence="low",
                detail=name,
            )
    if low == "base":
        result.set_field(
            "checklist_group",
            "base",
            source="enrichment_sheet",
            confidence="low",
            detail=name,
        )
    return result


def merge_inference(*parts: InferredMetadata) -> InferredMetadata:
    """Merge with precedence: later parts overwrite only at >= confidence.

    Call order should be: enrichment → section → columns (columns last / highest).
    """
    merged = InferredMetadata()
    for part in parts:
        for name, ev in part.evidence.items():
            # Skip ambiguous "unset" rookie sentinel
            if name == "rookie_card" and ev.value is None:
                merged.warnings.extend(
                    [w for w in ([ev.warning] if ev.warning else []) + part.warnings]
                )
                continue
            merged.set_field(
                name,
                ev.value,
                source=ev.source,
                confidence=ev.confidence,
                detail=ev.detail,
                warning=ev.warning,
            )
        for warning in part.warnings:
            if warning not in merged.warnings:
                merged.warnings.append(warning)
    return merged


def infer_row_metadata(
    *,
    card_number: Optional[str] = None,
    player_name: Optional[str] = None,
    team: Optional[str] = None,
    subset: Optional[str] = None,
    parallel: Optional[str] = None,
    variation: Optional[str] = None,
    notes: Optional[str] = None,
    source_section: Optional[str] = None,
    source_sheet: Optional[str] = None,
    column_values: Optional[Dict[str, Optional[str]]] = None,
) -> InferredMetadata:
    cols = column_values or {}
    section_title = (source_section or subset or "").strip() or None
    section_inf = infer_from_section_title(section_title)
    column_inf = infer_from_column_values(
        rookie_raw=cols.get("rookie_card") or cols.get("is_rookie"),
        autograph_raw=cols.get("autograph") or cols.get("is_autograph"),
        memorabilia_raw=cols.get("memorabilia") or cols.get("is_memorabilia"),
        parallel_raw=parallel or cols.get("parallel"),
        variation_raw=variation or cols.get("variation") or cols.get("variation_name"),
        notes_raw=notes or cols.get("notes"),
        print_run_raw=cols.get("print_run") or cols.get("serial_numbered"),
        card_number=card_number,
    )
    sheet_inf = infer_from_enrichment_sheet_name(source_sheet)

    # Precedence: sheet enrichment (low) < section < explicit columns
    merged = merge_inference(sheet_inf, section_inf, column_inf)

    # Fill classification defaults when missing
    class_fields = classification_fields(
        card_number=card_number,
        player_name=player_name,
        team=team,
        subset=subset or section_title,
        parallel=merged.parallel_name or parallel,
    )
    if merged.checklist_group is None:
        merged.set_field(
            "checklist_group",
            class_fields["checklist_group"],
            source="classification",
            confidence="medium",
        )
    if merged.subset_name is None and class_fields.get("subset_name"):
        merged.set_field(
            "subset_name",
            class_fields["subset_name"],
            source="classification",
            confidence="medium",
        )
    if merged.parallel_name is None and class_fields.get("parallel_name"):
        merged.set_field(
            "parallel_name",
            class_fields["parallel_name"],
            source="classification",
            confidence="medium",
        )
    if (
        merged.insert_name is None
        and (merged.checklist_group or class_fields["checklist_group"]) == "insert"
        and (subset or section_title)
    ):
        merged.set_field(
            "insert_name",
            subset or section_title,
            source="classification",
            confidence="low",
        )

    return merged


def evidence_to_json(evidence: Dict[str, FieldEvidence]) -> str:
    return json.dumps({k: v.to_dict() for k, v in evidence.items()}, sort_keys=True)


def confidence_summary(evidence: Dict[str, FieldEvidence]) -> str:
    if not evidence:
        return "none"
    ranks = {"high": 3, "medium": 2, "low": 1, "none": 0}
    best = max((ranks.get(v.confidence, 0) for v in evidence.values()), default=0)
    return {3: "high", 2: "medium", 1: "low", 0: "none"}.get(best, "none")


def display_labels_from_flags(
    *,
    rookie_card: bool = False,
    autograph: bool = False,
    memorabilia: bool = False,
    is_numbered: bool = False,
    serial_number_limit: Optional[int] = None,
    print_run_text: Optional[str] = None,
    parallel_name: Optional[str] = None,
    include_parallel_name: bool = False,
) -> List[str]:
    labels: List[str] = []
    if rookie_card:
        labels.append("Rookie")
    if autograph:
        labels.append("Auto")
    if memorabilia:
        labels.append("Relic")
    if include_parallel_name and parallel_name:
        labels.append(parallel_name)
    if is_numbered:
        if serial_number_limit:
            labels.append(f"/{serial_number_limit}")
        elif print_run_text:
            labels.append(print_run_text)
        else:
            labels.append("Numbered")
    return labels


def apply_inference_to_mapping(
    inferred: InferredMetadata,
    *,
    locked_fields: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Flatten inference into CatalogCard-assignable values."""
    locked = set(locked_fields or [])
    out: Dict[str, Any] = {
        "metadata_evidence": evidence_to_json(inferred.evidence),
        "metadata_confidence": confidence_summary(inferred.evidence),
    }
    mapping = {
        "checklist_group": inferred.checklist_group,
        "subset_name": inferred.subset_name,
        "insert_name": inferred.insert_name,
        "parallel_name": inferred.parallel_name,
        "variation_name": inferred.variation_name,
        "card_type": inferred.card_type,
        "rookie_card": inferred.rookie_card,
        "autograph": inferred.autograph,
        "memorabilia": inferred.memorabilia,
        "is_numbered": inferred.is_numbered,
        "serial_number_limit": inferred.serial_number_limit,
        "print_run_text": inferred.print_run_text,
    }
    for key, value in mapping.items():
        if key in locked:
            continue
        if value is None:
            continue
        out[key] = value
    return out
