"""Smart workbook analysis for trading-card checklist XLSX/CSV files."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.services.checklist_classification import (
    classification_fields,
    classify_checklist_group,
    normalize_number,
    normalize_text,
)
from app.services.checklist_file_columns import (
    detect_header_row,
    score_sheet_as_checklist,
    suggest_column_mapping,
)
from app.services.checklist_file_parse import ParsedWorkbook, SheetGrid, normalize_cell_value

COUNT_LABEL_RE = re.compile(
    r"^\s*\d+\s+cards?\s*$", re.IGNORECASE
)
NOTE_RE = re.compile(
    r".+:\s*#?s?\s*\d+\s*[-–—]\s*\d+", re.IGNORECASE
)
CARD_NUMBER_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,31}$"
)
YEAR_RE = re.compile(r"(19|20)\d{2}(?:\s*[-/]\s*\d{2,4})?")

CANONICAL_SHEET_ALIASES = (
    "full checklist",
    "complete checklist",
    "checklist",
    "master checklist",
    "full set",
)
ENRICHMENT_SHEET_ALIASES = (
    "teams",
    "by team",
    "team checklist",
    "team reference",
)
AUTOGRAPH_HINTS = (
    "signature",
    "signatures",
    "autograph",
    "autographs",
    "auto",
    "signs",
)


@dataclass
class AnalyzedCard:
    card_number: str
    player_name: str
    team: Optional[str]
    subset: str
    parallel: str
    sheet_name: str
    raw: Dict[str, Optional[str]] = field(default_factory=dict)
    source_section: Optional[str] = None
    source_row: Optional[int] = None
    variation: str = ""
    notes: Optional[str] = None
    rookie_raw: Optional[str] = None
    autograph_raw: Optional[str] = None
    memorabilia_raw: Optional[str] = None
    print_run_raw: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


def normalize_player_name(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = unicodedata.normalize("NFC", str(value)).strip()
    text = text.rstrip(",").strip()
    text = re.sub(r"\s+", " ", text)
    return text or None


def parse_metadata_from_filename(file_name: str) -> Dict[str, Optional[str]]:
    stem = re.sub(r"\.[^.]+$", "", file_name or "")
    year = None
    m = YEAR_RE.search(stem.replace("_", "-"))
    if m:
        year = m.group(0).replace(" ", "")
    stem_norm = stem.replace("_", "-")
    parts = [p for p in re.split(r"[-]+", stem_norm) if p]
    manufacturer = None
    brand = None
    sport = None
    for i, part in enumerate(parts):
        low = part.lower()
        if low in {"topps", "panini", "upper", "deck", "fleer", "donruss"}:
            if low == "upper" and i + 1 < len(parts) and parts[i + 1].lower() == "deck":
                manufacturer = "Upper Deck"
            elif low != "deck":
                manufacturer = part.title() if low != "topps" else "Topps"
        if low in {"basketball", "baseball", "football", "hockey", "soccer"}:
            sport = part.title()
        if low in {"nba", "mlb", "nfl", "nhl"} and brand is None:
            rest = []
            for j in range(i, len(parts)):
                if parts[j].lower() in {"basketball", "baseball", "checklist", "complete"}:
                    break
                if YEAR_RE.fullmatch(parts[j].replace(" ", "")):
                    continue
                if parts[j].lower() in {"topps", "panini", "upper", "deck"}:
                    continue
                # skip bare year fragments like 26 after 2025-26 split
                if parts[j].isdigit() and len(parts[j]) <= 4:
                    continue
                rest.append(parts[j])
            if rest:
                brand = " ".join(rest)
    if brand is None:
        for i, part in enumerate(parts):
            if part.lower() in {"hoops", "prizm", "optic", "mosaic", "chrome", "select"}:
                brand = part.title()
                if i > 0 and parts[i - 1].lower() == "nba":
                    brand = f"NBA {part.title()}"
                break
    return {
        "year": year,
        "manufacturer": manufacturer,
        "brand": brand,
        "sport": sport,
        "set_name": brand,
    }


def classify_row_cells(
    a: Optional[str],
    b: Optional[str],
    c: Optional[str],
    *,
    has_section_context: bool,
) -> str:
    vals = [a, b, c]
    nonempty = [v for v in vals if v]
    if not nonempty:
        return "blank"
    if len(nonempty) == 1 and a and not b and not c:
        if COUNT_LABEL_RE.match(a):
            return "count_label"
        if NOTE_RE.match(a) or ("#" in a and ":" in a):
            return "explanatory_note"
        return "section_title"
    if a and b and _looks_like_card_number(a) and _looks_like_player(b):
        return "card_row"
    if has_section_context and a and b and not _looks_like_header(a, b, c):
        # Under a section, tolerate slightly odd numbers.
        if _looks_like_player(b):
            return "card_row"
    if _looks_like_header(a, b, c):
        return "header"
    return "unknown"


def _looks_like_card_number(value: str) -> bool:
    text = value.strip()
    if not text:
        return False
    # Pure integers (including Excel ints already normalized)
    if re.fullmatch(r"\d{1,6}", text):
        return True
    return bool(CARD_NUMBER_RE.match(text)) and not COUNT_LABEL_RE.match(text)


def _looks_like_player(value: str) -> bool:
    text = normalize_player_name(value) or ""
    if len(text) < 2:
        return False
    if COUNT_LABEL_RE.match(text):
        return False
    # Reject pure numbers
    if re.fullmatch(r"\d+", text):
        return False
    return any(ch.isalpha() for ch in text)


def _looks_like_header(a: Optional[str], b: Optional[str], c: Optional[str]) -> bool:
    joined = " ".join(x.lower() for x in (a, b, c) if x)
    return any(
        token in joined
        for token in ("card #", "card number", "player", "athlete", "subset", "team")
    ) and not _looks_like_card_number(a or "")


def _sheet_name_score(name: str) -> int:
    low = name.strip().lower()
    score = 0
    if low in CANONICAL_SHEET_ALIASES or "full checklist" in low:
        score += 100
    if low in ENRICHMENT_SHEET_ALIASES or low.startswith("team"):
        score -= 80
    if low in {"base", "inserts", "autographs", "parallels"}:
        score += 10
    return score


def _is_enrichment_sheet(name: str) -> bool:
    low = name.strip().lower()
    return low in ENRICHMENT_SHEET_ALIASES or low.startswith("team")


def _section_is_autograph(section: str) -> bool:
    low = section.lower()
    return any(h in low for h in AUTOGRAPH_HINTS)


def parse_sectioned_sheet(sheet: SheetGrid) -> Dict[str, Any]:
    section: Optional[str] = None
    cards: List[AnalyzedCard] = []
    skipped_blank = 0
    skipped_note = 0
    skipped_count = 0
    skipped_unknown = 0
    section_count = 0
    for row_index, row in enumerate(sheet.rows, start=1):
        cells = [(normalize_cell_value(c) if c is not None else None) for c in row[:4]]
        while len(cells) < 3:
            cells.append(None)
        a, b, c = cells[0], cells[1], cells[2]
        kind = classify_row_cells(a, b, c, has_section_context=bool(section))
        if kind == "blank":
            skipped_blank += 1
            continue
        if kind == "count_label":
            skipped_count += 1
            continue
        if kind == "explanatory_note":
            skipped_note += 1
            continue
        if kind == "section_title":
            section = a
            section_count += 1
            continue
        if kind == "header":
            continue
        if kind == "card_row" and a and b:
            player = normalize_player_name(b) or b
            subset = section or ""
            cards.append(
                AnalyzedCard(
                    card_number=str(a).strip(),
                    player_name=player,
                    team=c,
                    subset=subset,
                    parallel="",
                    sheet_name=sheet.name,
                    source_section=section,
                    source_row=row_index,
                    raw={
                        "A": a,
                        "B": b,
                        "C": c,
                        "section": section,
                        "sheet": sheet.name,
                        "row": str(row_index),
                    },
                )
            )
            continue
        skipped_unknown += 1
    return {
        "cards": cards,
        "section_count": section_count,
        "skipped_blank_count": skipped_blank,
        "skipped_note_count": skipped_note + skipped_count,
        "skipped_unknown_count": skipped_unknown,
        "strategy": "sectioned_sheet",
    }


def parse_conventional_sheet(sheet: SheetGrid) -> Dict[str, Any]:
    header_row, headers, header_score = detect_header_row(sheet.rows)
    mapping = suggest_column_mapping(headers)
    cards: List[AnalyzedCard] = []
    skipped_blank = 0
    skipped_unknown = 0
    for row_offset, row in enumerate(sheet.rows[header_row + 1 :], start=header_row + 2):
        if not any(str(c or "").strip() for c in row):
            skipped_blank += 1
            continue
        item = {
            headers[i] if i < len(headers) else f"Column {i + 1}": (
                row[i] if i < len(row) else None
            )
            for i in range(max(len(headers), len(row)))
        }

        def get(field: str) -> Optional[str]:
            src = mapping.get(field)
            if not src:
                return None
            val = item.get(src)
            return str(val).strip() if val is not None and str(val).strip() else None

        number = get("card_number")
        player = normalize_player_name(get("player_name"))
        if not number and not player:
            skipped_unknown += 1
            continue
        raw_values = {
            str(k): (None if v is None else str(v)) for k, v in item.items()
        }
        cards.append(
            AnalyzedCard(
                card_number=number or "",
                player_name=player or (f"Card {number}" if number else ""),
                team=get("team"),
                subset=get("subset") or "",
                parallel=get("parallel") or "",
                variation=get("variation") or "",
                notes=get("notes"),
                rookie_raw=get("rookie_card"),
                autograph_raw=get("autograph"),
                memorabilia_raw=get("memorabilia"),
                print_run_raw=get("print_run"),
                sheet_name=sheet.name,
                source_section=get("subset"),
                source_row=row_offset,
                raw=raw_values,
            )
        )
    return {
        "cards": cards,
        "section_count": 0,
        "skipped_blank_count": skipped_blank,
        "skipped_note_count": 0,
        "skipped_unknown_count": skipped_unknown,
        "strategy": "conventional_table",
        "header_row": header_row,
        "headers": headers,
        "mapping": mapping,
        "header_score": header_score,
    }


def score_sectioned_quality(parsed: Dict[str, Any]) -> int:
    cards: List[AnalyzedCard] = parsed["cards"]
    if not cards:
        return 0
    score = min(len(cards), 500)
    score += parsed.get("section_count", 0) * 15
    if parsed.get("skipped_note_count", 0) > 0:
        score += 10  # notes recognized is a good signal
    return score


def dedupe_cards(cards: Sequence[AnalyzedCard]) -> Tuple[List[AnalyzedCard], int]:
    seen: Dict[Tuple[str, ...], AnalyzedCard] = {}
    duplicates = 0
    for card in cards:
        number = normalize_number(card.card_number)
        subset = normalize_text(card.subset)
        parallel = normalize_text(card.parallel)
        if number:
            key: Tuple[str, ...] = ("num", number, subset, parallel)
        else:
            key = (
                "full",
                number,
                normalize_text(card.player_name),
                subset,
                parallel,
            )
        if key in seen:
            duplicates += 1
            # Prefer keeping a team if the duplicate lacked one.
            existing = seen[key]
            if not existing.team and card.team:
                existing.team = card.team
            continue
        seen[key] = card
    return list(seen.values()), duplicates


def counts_by_group(cards: Sequence[AnalyzedCard]) -> Dict[str, int]:
    counts = {"base": 0, "insert": 0, "parallel": 0, "other": 0, "autograph": 0}
    for card in cards:
        group = classify_checklist_group(subset=card.subset or None, parallel=card.parallel or None)
        counts[group] = counts.get(group, 0) + 1
        if _section_is_autograph(card.subset):
            counts["autograph"] += 1
    return counts


def analyze_workbook(parsed: ParsedWorkbook) -> Dict[str, Any]:
    """Recognize a workbook via the Recognition Engine (legacy-compatible output).

    Pipeline: Workbook → Recognition → Canonical Checklist → prepared_rows.
    Makes zero external calls.
    """
    from app.services.checklist_recognition import recognize_workbook

    return recognize_workbook(parsed).to_legacy_analysis()
