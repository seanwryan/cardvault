"""Parse manufacturer parallel lists pasted as plain text."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional

# Strip odds / pack / exclusive notes in parentheses.
_PARENS_RE = re.compile(r"\([^)]*\)")
# Trailing serial markers: /275, #/50, 1/1, #1/1
_SERIAL_TAIL_RE = re.compile(
    r"""
    [\s\-–—]*          # optional separators
    (?:\#\s*)?         # optional #
    (?:
        (?P<one_of_one>1\s*/\s*1)
        |
        /\s*(?P<limit>\d{1,6})
    )
    \s*$
    """,
    re.VERBOSE | re.IGNORECASE,
)
_BULLET_RE = re.compile(r"^[\s>*•\-–—]+")


@dataclass(frozen=True)
class ParsedParallel:
    name: str
    serial_limit: Optional[int]
    one_of_one: bool
    raw_line: str
    sort_order: int


def _is_section_header(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    if stripped.endswith(":"):
        return True
    lower = stripped.lower()
    header_keywords = (
        "parallels",
        "hobby",
        "jumbo",
        "retail",
        "blaster",
        "hanger",
        "fanatics",
        "insert parallels",
        "base parallels",
    )
    # Short title-like lines without a serial marker.
    if "/" not in stripped and any(k in lower for k in header_keywords):
        # Allow actual parallel names that contain those words (e.g. "Green Hoops").
        if lower in {
            "parallels",
            "base parallels",
            "hobby/jumbo parallels",
            "hobby parallels",
            "jumbo parallels",
            "retail parallels",
            "insert parallels",
        } or stripped.endswith("Parallels"):
            return True
        if lower.endswith("parallels") and len(stripped.split()) <= 4:
            return True
    return False


def parse_parallel_line(raw_line: str, *, sort_order: int = 0) -> Optional[ParsedParallel]:
    """Parse a single manufacturer parallel line."""
    original = raw_line.rstrip("\n")
    line = original.strip()
    if not line:
        return None
    line = _BULLET_RE.sub("", line).strip()
    if not line or _is_section_header(line):
        return None

    cleaned = _PARENS_RE.sub("", line).strip()
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -–—\t")
    if not cleaned or _is_section_header(cleaned):
        return None

    one_of_one = False
    serial_limit: Optional[int] = None
    name = cleaned

    match = _SERIAL_TAIL_RE.search(cleaned)
    if match:
        name = cleaned[: match.start()].strip(" -–—\t")
        if match.group("one_of_one"):
            one_of_one = True
            serial_limit = 1
        elif match.group("limit"):
            serial_limit = int(match.group("limit"))
            one_of_one = serial_limit == 1

    name = re.sub(r"\s{2,}", " ", name).strip(" -–—\t")
    if not name:
        return None
    # Reject leftover pure odds fragments.
    if re.fullmatch(r"[\d\s:/.,\-–—]+", name):
        return None

    return ParsedParallel(
        name=name,
        serial_limit=serial_limit,
        one_of_one=one_of_one,
        raw_line=original.strip(),
        sort_order=sort_order,
    )


def parse_parallel_list(text: str) -> List[ParsedParallel]:
    """Parse a pasted manufacturer parallel list, preserving order.

    Duplicate names keep the first occurrence (and its serial limit).
    """
    results: List[ParsedParallel] = []
    seen: set[str] = set()
    order = 0
    for raw in (text or "").splitlines():
        parsed = parse_parallel_line(raw, sort_order=order)
        if parsed is None:
            continue
        key = parsed.name.casefold()
        if key in seen:
            continue
        seen.add(key)
        results.append(
            ParsedParallel(
                name=parsed.name,
                serial_limit=parsed.serial_limit,
                one_of_one=parsed.one_of_one,
                raw_line=parsed.raw_line,
                sort_order=order,
            )
        )
        order += 1
    return results
