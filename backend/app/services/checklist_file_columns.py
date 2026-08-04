"""Column aliases and header/sheet scoring for checklist file imports."""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

# Target CardVault fields
TARGET_FIELDS = (
    "card_number",
    "player_name",
    "team",
    "subset",
    "parallel",
    "variation",
    "rookie_card",
    "autograph",
    "memorabilia",
    "print_run",
    "sport",
    "year",
    "manufacturer",
    "brand",
    "image_url",
    "notes",
    "source_record_id",
)

REQUIRED_ANY_OF = ("card_number", "player_name")

COLUMN_ALIASES: Dict[str, Tuple[str, ...]] = {
    "card_number": (
        "card #",
        "card no",
        "card no.",
        "card number",
        "cardnumber",
        "number",
        "no",
        "no.",
        "checklist number",
        "checklist #",
        "#",
        "card",
    ),
    "player_name": (
        "player",
        "player name",
        "name",
        "athlete",
        "subject",
        "subject name",
        "card subject",
        "player/athlete",
    ),
    "team": (
        "team",
        "club",
        "organization",
        "org",
        "franchise",
    ),
    "subset": (
        "subset",
        "insert",
        "insert set",
        "insert name",
        "program",
        "set",
        "checklist",
        "group",
        "series",
        "subset/insert",
        "card set",
        "set name",
    ),
    "parallel": (
        "parallel",
        "parallel name",
        "color",
        "parallel/variation",
    ),
    "variation": (
        "variation",
        "variant",
        "variation name",
        "var",
    ),
    "rookie_card": (
        "rookie",
        "rc",
        "rookie card",
        "is rookie",
        "rookie?",
    ),
    "autograph": (
        "auto",
        "autograph",
        "autographed",
        "signed",
        "signature",
        "is autograph",
    ),
    "memorabilia": (
        "memorabilia",
        "relic",
        "patch",
        "jersey",
        "mem",
        "is memorabilia",
    ),
    "print_run": (
        "serial numbered",
        "numbered to",
        "print run",
        "print run text",
        "/#",
        "serial",
        "numbered",
        "serial number",
    ),
    "sport": ("sport",),
    "year": ("year", "season", "year/season"),
    "manufacturer": (
        "manufacturer",
        "maker",
        "company",
        "publisher",
    ),
    "brand": (
        "brand",
        "product",
        "release",
        "product name",
    ),
    "image_url": (
        "image",
        "image url",
        "photo url",
        "photo",
        "img",
        "picture",
    ),
    "notes": (
        "notes",
        "description",
        "comment",
        "comments",
    ),
    "source_record_id": (
        "id",
        "card id",
        "external id",
        "source id",
        "provider id",
        "record id",
    ),
}


def normalize_header(value: Optional[str]) -> str:
    text = (value or "").strip().lower()
    text = text.replace("&", " and ")
    text = re.sub(r"[_\-/\\|]+", " ", text)
    text = re.sub(r"[^\w\s#.]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def suggest_field_for_header(header: str) -> Optional[str]:
    norm = normalize_header(header)
    if not norm:
        return None
    for field, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if norm == normalize_header(alias):
                return field
    # Loose contains for longer headers.
    for field, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            alias_n = normalize_header(alias)
            if len(alias_n) >= 4 and (alias_n in norm or norm in alias_n):
                return field
    return None


def suggest_column_mapping(headers: Sequence[str]) -> Dict[str, Optional[str]]:
    """Map target field → source header (or None). One source column per field."""
    mapping: Dict[str, Optional[str]] = {field: None for field in TARGET_FIELDS}
    used_headers: set[str] = set()
    # Prefer exact matches in field priority order.
    priority = (
        "card_number",
        "player_name",
        "team",
        "subset",
        "parallel",
        "variation",
        "rookie_card",
        "autograph",
        "memorabilia",
        "print_run",
        "sport",
        "year",
        "manufacturer",
        "brand",
        "image_url",
        "notes",
        "source_record_id",
    )
    for field in priority:
        for header in headers:
            if header in used_headers:
                continue
            if suggest_field_for_header(header) == field:
                mapping[field] = header
                used_headers.add(header)
                break
    return mapping


def score_header_row(cells: Sequence[Optional[str]]) -> int:
    """Higher is better — count recognizable checklist headers."""
    score = 0
    seen_fields: set[str] = set()
    for cell in cells:
        field = suggest_field_for_header(str(cell) if cell is not None else "")
        if field and field not in seen_fields:
            seen_fields.add(field)
            score += 3 if field in {"card_number", "player_name"} else 1
    if "card_number" in seen_fields and "player_name" in seen_fields:
        score += 5
    return score


def detect_header_row(
    rows: Sequence[Sequence[Optional[str]]],
    *,
    max_scan: int = 25,
) -> Tuple[int, List[str], int]:
    """Return (header_row_index, headers, score)."""
    best_idx = 0
    best_score = -1
    best_headers: List[str] = []
    limit = min(len(rows), max_scan)
    for idx in range(limit):
        row = rows[idx]
        headers = [
            str(cell).strip() if cell is not None and str(cell).strip() else f"Column {i + 1}"
            for i, cell in enumerate(row)
        ]
        # Skip entirely blank-looking header candidates.
        if not any(str(c or "").strip() for c in row):
            continue
        score = score_header_row([str(c) if c is not None else "" for c in row])
        if score > best_score:
            best_score = score
            best_idx = idx
            best_headers = headers
    if best_score < 0 and rows:
        best_headers = [
            str(cell).strip() if cell is not None and str(cell).strip() else f"Column {i + 1}"
            for i, cell in enumerate(rows[0])
        ]
        best_score = 0
    return best_idx, best_headers, max(best_score, 0)


def score_sheet_as_checklist(
    sample_rows: Sequence[Sequence[Optional[str]]],
) -> int:
    if not sample_rows:
        return 0
    _, _, header_score = detect_header_row(sample_rows)
    non_empty = sum(
        1
        for row in sample_rows
        if any(str(c or "").strip() for c in row)
    )
    return header_score * 10 + min(non_empty, 20)
