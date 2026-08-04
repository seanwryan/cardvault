"""Parse plain-text manufacturer master card lists into hierarchical structure.

Central rule: a line is not a checklist group unless there is positive
structural evidence that it is one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Set

# Odds / exclusive notes in parentheses.
_PARENS_RE = re.compile(r"\(([^)]*)\)")
_SERIAL_TAIL_RE = re.compile(
    r"""
    [\s\-–—]*
    (?:\#\s*)?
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
_CARD_COUNT_RE = re.compile(
    r"^(\d+)\s+cards?\s*$",
    re.IGNORECASE,
)
_CARD_ROW_RE = re.compile(
    r"""
    ^
    (?P<number>
        (?:
            [A-Za-z]{1,8}-[A-Za-z0-9]{1,8}
            |
            \d+[A-Za-z0-9\-]*
        )
    )
    \s+
    (?P<player>[A-Za-z].+?)
    (?:
        ,\s*
        (?P<team>.+)
    )?
    $
    """,
    re.VERBOSE,
)
_SHOPPING_RE = re.compile(
    r"""
    (?:
        shop\s+now
        |buy\s+(?:blaster|hobby|jumbo|hanger|box)
        |topps\.com
        |fanatics\.com
        |add\s+to\s+cart
        |free\s+shipping
        |\$\d
        |https?://
        |www\.
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)
# eBay / marketplace footer CTAs that mention real insert names and must never
# become checklist groups (e.g. "Shop for Jam Packed inserts on eBay").
_FOOTER_RE = re.compile(
    r"""
    (?:
        ^shop\s+for\b
        |\bon\s+ebay\b
        |^buy\s+on\b
        |^see\s+also\b
        |^shop\s+(?:this|these|all)\b
        |available\s+(?:on|at)\s+ebay
        |find\s+(?:it|them|this)\s+on\s+ebay
        |check\s+(?:it|them)\s+out\s+on\s+ebay
        |^related\s+(?:products|items|listings)\b
        |^more\s+from\s+(?:this|the)\s+set\b
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)
_RANGE_RE = re.compile(
    r"""
    ^
    (?P<label>.+?)
    \s*:\s*
    \#?\s*s\.?\s*
    (?P<start>\d{1,6})
    \s*[-–—]\s*
    (?P<end>\d{1,6})
    \s*$
    """,
    re.IGNORECASE | re.VERBOSE,
)
_ODDS_RATIO_RE = re.compile(
    r"\b1\s*:\s*\d{1,3}(?:,\d{3})*\b",
    re.IGNORECASE,
)
_PACKAGING_TERMS = (
    "hobby",
    "jumbo",
    "value",
    "hanger",
    "fanatics",
    "retail",
    "blaster",
    "mega",
    "fat pack",
    "rack",
)
_PROSE_HINTS = re.compile(
    r"""
    (?:
        here'?s\s+the\s+full
        |easy[- ]to[- ]scroll
        |in\s+one\s+easy
        |checklist\s+in\s+one
        |scroll\s+spot
        |welcome\s+to
        |this\s+(?:page|list|guide)
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)

_TOP_LEVEL_CATEGORIES = {
    "autographs": "autograph",
    "autograph": "autograph",
    "inserts": "insert",
    "insert": "insert",
    "base": "base",
}

# Lines that are both a top-level label and a real group heading.
_CATEGORY_AND_GROUP = {
    "base set": "base",
}

_VARIANT_SECTION_HEADINGS = {
    "parallels": "parallel",
    "parallel": "parallel",
    "versions": "version",
    "version": "version",
}

# Hard-negative kinds: never groups, never AI ambiguous sections.
HARD_NEGATIVE_KINDS = frozenset(
    {
        "odds_line",
        "range_description",
        "shopping_or_link",
        "footer",
        "introductory_prose",
        "blank",
        "card_count",
        "variant_heading",
    }
)

LineKind = str  # blank | top_level_category | group_heading | ...


@dataclass
class ClassifiedLine:
    line_number: int  # 1-based
    raw: str
    text: str
    kind: LineKind
    range_label: Optional[str] = None
    range_start: Optional[int] = None
    range_end: Optional[int] = None
    rejection_reason: Optional[str] = None


@dataclass
class RangeDescription:
    range_label: str
    range_start: int
    range_end: int
    raw_range_line: str
    line_number: Optional[int] = None


@dataclass
class ParsedVariantLine:
    name: str
    serial_limit: Optional[int]
    one_of_one: bool
    odds_text: Optional[str]
    raw_line: str
    sort_order: int
    variant_type: str


@dataclass
class ParsedCardRow:
    card_number: str
    player_name: str
    team: Optional[str]
    raw_line: str


@dataclass
class ParsedMasterGroup:
    name: str
    category: str
    expected_card_count: Optional[int] = None
    variant_section: Optional[str] = None  # parallel | version
    variants: List[ParsedVariantLine] = field(default_factory=list)
    card_rows: List[ParsedCardRow] = field(default_factory=list)
    sort_order: int = 0
    has_standard: bool = True
    source_heading: Optional[str] = None
    source_line_start: Optional[int] = None
    source_line_end: Optional[int] = None
    source_lines: List[str] = field(default_factory=list)
    ambiguous: bool = False
    ambiguous_reasons: List[str] = field(default_factory=list)
    range_metadata: List[RangeDescription] = field(default_factory=list)
    eligibility_reason: Optional[str] = None


@dataclass
class DiscardedCandidate:
    line_number: int
    raw_line: str
    classification: str
    rejection_reason: str


@dataclass
class ParsedMasterList:
    groups: List[ParsedMasterGroup] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    category_count: int = 0
    raw_lines: List[str] = field(default_factory=list)
    classified_lines: List[ClassifiedLine] = field(default_factory=list)
    discarded_candidates: List[DiscardedCandidate] = field(default_factory=list)
    ignored_diagnostics: List[Dict[str, object]] = field(default_factory=list)


def normalize_group_name(value: str) -> str:
    """Normalize group names for matching (punctuation, dashes, apostrophes)."""
    text = (value or "").strip().casefold()
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = text.replace("\u2013", "-").replace("\u2014", "-").replace("–", "-").replace("—", "-")
    text = re.sub(r"[^\w\s\-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_variant_line(
    raw_line: str,
    *,
    sort_order: int = 0,
    variant_type: str = "parallel",
) -> Optional[ParsedVariantLine]:
    """Parse a single parallel/version line, stripping odds from the display name."""
    original = raw_line.rstrip("\n").strip()
    if not original:
        return None
    line = _BULLET_RE.sub("", original).strip()
    if not line or _is_footer_or_shopping(line):
        return None
    if _is_odds_only_line(line):
        return None
    if _is_range_description(line):
        return None

    odds_parts = [m.group(1).strip() for m in _PARENS_RE.finditer(line) if m.group(1).strip()]
    odds_text = "; ".join(odds_parts) if odds_parts else None
    cleaned = _PARENS_RE.sub("", line).strip()
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -–—\t")
    if not cleaned:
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
    if re.fullmatch(r"[\d\s:/.,\-–—]+", name):
        return None
    if re.fullmatch(r"[^\w]+", name, flags=re.UNICODE):
        return None
    if name.casefold() in _VARIANT_SECTION_HEADINGS:
        return None
    if _is_odds_only_line(name):
        return None

    return ParsedVariantLine(
        name=name,
        serial_limit=serial_limit,
        one_of_one=one_of_one,
        odds_text=odds_text,
        raw_line=original,
        sort_order=sort_order,
        variant_type=variant_type,
    )


def _is_shopping_line(line: str) -> bool:
    return bool(_SHOPPING_RE.search(line))


def _is_footer_line(line: str) -> bool:
    """True for marketplace/footer CTAs that must never become groups."""
    text = (line or "").strip()
    if not text:
        return False
    return bool(_FOOTER_RE.search(text))


def _is_footer_or_shopping(line: str) -> bool:
    return _is_shopping_line(line) or _is_footer_line(line)


def _is_top_level_category(line: str) -> Optional[str]:
    key = line.strip().casefold()
    if key in _CATEGORY_AND_GROUP:
        return None  # handled as group heading with category
    return _TOP_LEVEL_CATEGORIES.get(key)


def _is_category_and_group(line: str) -> Optional[str]:
    return _CATEGORY_AND_GROUP.get(line.strip().casefold())


def _is_variant_section(line: str) -> Optional[str]:
    key = line.strip().casefold().rstrip(":")
    return _VARIANT_SECTION_HEADINGS.get(key)


def _is_range_description(line: str) -> bool:
    return bool(_RANGE_RE.match(line.strip()))


def _parse_range_description(line: str) -> Optional[RangeDescription]:
    match = _RANGE_RE.match(line.strip())
    if not match:
        return None
    return RangeDescription(
        range_label=match.group("label").strip(),
        range_start=int(match.group("start")),
        range_end=int(match.group("end")),
        raw_range_line=line.strip(),
    )


def _has_packaging_term(line: str) -> bool:
    lower = line.casefold()
    return any(term in lower for term in _PACKAGING_TERMS)


def _is_odds_only_line(line: str) -> bool:
    """True when the line is pack-odds metadata, not a variant or group."""
    text = line.strip()
    if not text:
        return False
    # Strip outer parens if the whole line is parenthetical odds
    inner = text
    if text.startswith("(") and text.endswith(")"):
        inner = text[1:-1].strip()
    if not _ODDS_RATIO_RE.search(inner):
        return False
    if not _has_packaging_term(inner):
        return False
    # Real variant lines typically have a color/name before /serial or 1/1,
    # and may include odds only in parentheses.
    without_parens = _PARENS_RE.sub("", text).strip()
    if _SERIAL_TAIL_RE.search(without_parens):
        # e.g. "Rainbow Yellow /275 (Hobby – 1:86; Jumbo – 1:13)" — not odds-only
        name_part = without_parens[: _SERIAL_TAIL_RE.search(without_parens).start()].strip()
        if name_part and not _is_odds_only_line(name_part):
            return False
    # If removing odds ratios leaves only packaging separators, it's odds-only.
    remainder = _ODDS_RATIO_RE.sub("", inner)
    remainder = re.sub(r"[\s;,/|–—\-]+", " ", remainder).strip()
    packaging_only = remainder.casefold()
    for term in _PACKAGING_TERMS:
        packaging_only = packaging_only.replace(term, " ")
    packaging_only = re.sub(r"\s+", " ", packaging_only).strip()
    return packaging_only == ""


def _parse_card_row(line: str) -> Optional[ParsedCardRow]:
    stripped = line.strip()
    if not stripped or _is_footer_or_shopping(stripped):
        return None
    if _CARD_COUNT_RE.match(stripped):
        return None
    if _is_odds_only_line(stripped) or _is_range_description(stripped):
        return None
    match = _CARD_ROW_RE.match(stripped)
    if not match:
        return None
    number = match.group("number").strip()
    player = match.group("player").strip()
    team = (match.group("team") or "").strip() or None
    if len(player) < 2:
        return None
    if player.casefold() in _VARIANT_SECTION_HEADINGS:
        return None
    return ParsedCardRow(
        card_number=number,
        player_name=player,
        team=team,
        raw_line=stripped,
    )


def _looks_like_introductory_prose(line: str) -> bool:
    text = line.strip()
    if not text:
        return False
    if _PROSE_HINTS.search(text):
        return True
    words = text.split()
    # Long sentence-like lines are prose, not group titles.
    if len(words) >= 8 and ("." in text or "," in text or "'" in text or "’" in text):
        return True
    if len(words) >= 12:
        return True
    return False


def classify_line(raw: str, line_number: int) -> ClassifiedLine:
    """Context-free classification of a single master-list line."""
    text = raw.strip()
    if not text:
        return ClassifiedLine(line_number, raw, text, "blank")
    # Footer before shopping so "Shop for … on eBay" is explicitly footer.
    if _is_footer_line(text):
        return ClassifiedLine(line_number, raw, text, "footer")
    if _is_shopping_line(text):
        return ClassifiedLine(line_number, raw, text, "shopping_or_link")
    if _CARD_COUNT_RE.match(text):
        return ClassifiedLine(line_number, raw, text, "card_count")
    if _is_variant_section(text):
        return ClassifiedLine(line_number, raw, text, "variant_heading")
    if _is_category_and_group(text):
        return ClassifiedLine(line_number, raw, text, "group_heading")
    if _is_top_level_category(text):
        return ClassifiedLine(line_number, raw, text, "top_level_category")
    range_meta = _parse_range_description(text)
    if range_meta is not None:
        return ClassifiedLine(
            line_number,
            raw,
            text,
            "range_description",
            range_label=range_meta.range_label,
            range_start=range_meta.range_start,
            range_end=range_meta.range_end,
        )
    if _is_odds_only_line(text):
        return ClassifiedLine(line_number, raw, text, "odds_line")
    if _parse_card_row(text) is not None:
        return ClassifiedLine(line_number, raw, text, "card_row")
    if _looks_like_introductory_prose(text):
        return ClassifiedLine(line_number, raw, text, "introductory_prose")
    # Syntactic variant cue (serial / 1/1) — still not a group.
    if parse_variant_line(text) is not None and (
        _SERIAL_TAIL_RE.search(_PARENS_RE.sub("", text)) or text.endswith("1/1")
    ):
        return ClassifiedLine(line_number, raw, text, "variant_line")
    return ClassifiedLine(line_number, raw, text, "unknown")


def _normalize_xlsx_names(names: Optional[Iterable[str]]) -> Set[str]:
    return {normalize_group_name(n) for n in (names or []) if (n or "").strip()}


def _xlsx_aliases(xlsx_norms: Set[str]) -> Dict[str, str]:
    """Map alias norms → canonical xlsx normalized name."""
    aliases: Dict[str, str] = {}
    for name in xlsx_norms:
        aliases[name] = name
        # "base - highlights" ↔ "highlights"
        stripped = re.sub(r"^(base|hoops|topps|nba)\s+", "", name).strip()
        stripped = re.sub(r"^[-–—]\s*", "", stripped).strip()
        if stripped and stripped != name:
            aliases.setdefault(stripped, name)
        # "base highlights" without dash
        no_dash = name.replace("-", " ")
        no_dash = re.sub(r"\s+", " ", no_dash).strip()
        if no_dash != name:
            aliases.setdefault(no_dash, name)
    # Common hand aliases
    for alias, target in (
        ("highlights", "base highlights"),
        ("all stars", "base all stars"),
        ("rookie signatures", "hoops rookie signatures"),
    ):
        for xname in xlsx_norms:
            if target in xname or xname.endswith(alias):
                aliases.setdefault(alias, xname)
    return aliases


def _next_meaningful(classified: Sequence[ClassifiedLine], start_idx: int) -> Optional[ClassifiedLine]:
    j = start_idx
    while j < len(classified):
        item = classified[j]
        if item.kind != "blank":
            return item
        j += 1
    return None


def _lookahead_card_rows(
    classified: Sequence[ClassifiedLine], start_idx: int, *, limit: int = 8
) -> List[ClassifiedLine]:
    rows: List[ClassifiedLine] = []
    j = start_idx
    while j < len(classified) and len(rows) < limit:
        item = classified[j]
        j += 1
        if item.kind == "blank":
            continue
        if item.kind == "card_row":
            rows.append(item)
            continue
        break
    return rows


def _consistent_prefix(card_lines: Sequence[ClassifiedLine]) -> bool:
    prefixes: Set[str] = set()
    for item in card_lines:
        row = _parse_card_row(item.text)
        if not row:
            continue
        match = re.match(r"^([A-Za-z]{1,8})-", row.card_number)
        if match:
            prefixes.add(match.group(1).upper())
    return len(prefixes) == 1 and len(card_lines) >= 2


def group_eligibility(
    candidate: ClassifiedLine,
    *,
    following: Optional[ClassifiedLine],
    classified: Sequence[ClassifiedLine],
    index: int,
    xlsx_norms: Set[str],
    aliases: Dict[str, str],
) -> Optional[str]:
    """Return eligibility reason if the candidate may become a checklist group."""
    if candidate.kind in HARD_NEGATIVE_KINDS:
        return None
    if candidate.kind in {"card_row", "variant_line", "top_level_category", "footer"}:
        return None
    # Belt-and-suspenders: never promote footer/shopping even if misclassified.
    if _is_footer_or_shopping(candidate.text):
        return None

    text = candidate.text
    norm = normalize_group_name(text)

    if candidate.kind == "group_heading" or _is_category_and_group(text):
        return "known_category_group"

    if norm in xlsx_norms:
        return "xlsx_name_match"
    if norm in aliases:
        return "xlsx_alias_match"
    # Containment against xlsx names (brand-stripped)
    for xname in xlsx_norms:
        if norm == xname:
            return "xlsx_name_match"
        if len(norm) >= 6 and (norm in xname or xname in norm):
            return "xlsx_name_containment"

    if following is not None:
        if following.kind == "card_count":
            return "followed_by_card_count"
        if following.kind == "variant_heading":
            return "followed_by_variant_heading"

    upcoming_rows = _lookahead_card_rows(classified, index + 1)
    if _consistent_prefix(upcoming_rows):
        return "followed_by_prefixed_card_rows"

    return None


def parse_master_list(
    text: str,
    *,
    xlsx_group_names: Optional[Iterable[str]] = None,
) -> ParsedMasterList:
    """Parse a master card list into real checklist groups only.

    Pass normalized/raw XLSX group names when available so segmentation can
    require positive evidence before creating groups.
    """
    result = ParsedMasterList()
    if not (text or "").strip():
        return result

    lines = (text or "").splitlines()
    result.raw_lines = list(lines)
    classified = [classify_line(raw, idx + 1) for idx, raw in enumerate(lines)]
    result.classified_lines = classified

    xlsx_norms = _normalize_xlsx_names(xlsx_group_names)
    aliases = _xlsx_aliases(xlsx_norms)

    current_category = "other"
    current_group: Optional[ParsedMasterGroup] = None
    in_variant_section = False
    variant_type = "parallel"
    seen_categories: Set[str] = set()
    group_order = 0
    malformed_in_group = 0
    pending_odds: List[str] = []

    def touch_group(line_no: int, raw_line: str) -> None:
        if current_group is None:
            return
        if current_group.source_line_start is None:
            current_group.source_line_start = line_no
        current_group.source_line_end = line_no
        current_group.source_lines.append(raw_line.rstrip("\n"))

    def finish_group() -> None:
        nonlocal current_group, in_variant_section, malformed_in_group, pending_odds
        if current_group is None:
            return
        if pending_odds and current_group.variants:
            last = current_group.variants[-1]
            extra = "; ".join(pending_odds)
            last.odds_text = f"{last.odds_text}; {extra}" if last.odds_text else extra
        pending_odds = []
        if current_group.variant_section == "version":
            current_group.has_standard = False
        if malformed_in_group:
            current_group.ambiguous = True
            current_group.ambiguous_reasons.append(
                f"{malformed_in_group} malformed variant line(s)"
            )
        if (
            current_group.variant_section in {"parallel", "version"}
            and not current_group.variants
            and malformed_in_group > 0
        ):
            # Only ambiguous when variant-looking lines existed but failed to parse.
            current_group.ambiguous = True
            current_group.ambiguous_reasons.append(
                "Variant section present but no variants parsed"
            )
        elif (
            current_group.variant_section == "parallel"
            and not current_group.variants
            and malformed_in_group == 0
        ):
            # Parallels heading with no remaining variant lines → Standard only.
            current_group.has_standard = True
            current_group.ambiguous = False
            current_group.ambiguous_reasons = [
                r
                for r in current_group.ambiguous_reasons
                if "no variants parsed" not in r
            ]
        result.groups.append(current_group)
        current_group = None
        in_variant_section = False
        malformed_in_group = 0

    def discard(item: ClassifiedLine, reason: str) -> None:
        result.discarded_candidates.append(
            DiscardedCandidate(
                line_number=item.line_number,
                raw_line=item.text,
                classification=item.kind,
                rejection_reason=reason,
            )
        )
        result.ignored_diagnostics.append(
            {
                "line_number": item.line_number,
                "raw_line": item.text,
                "classification": item.kind,
                "reason": reason,
            }
        )

    def note_ignored(item: ClassifiedLine, reason: str) -> None:
        result.ignored_diagnostics.append(
            {
                "line_number": item.line_number,
                "raw_line": item.text,
                "classification": item.kind,
                "reason": reason,
            }
        )

    for idx, item in enumerate(classified):
        if item.kind == "blank":
            continue

        if item.kind in {"shopping_or_link", "footer"}:
            # Footer/shopping terminates the active section; never a group/variant.
            finish_group()
            note_ignored(
                item,
                "footer" if item.kind == "footer" else "shopping_or_link",
            )
            continue

        if item.kind == "introductory_prose":
            note_ignored(item, "introductory_prose")
            continue

        if item.kind == "odds_line":
            note_ignored(item, "odds metadata (not a group)")
            if in_variant_section and current_group is not None and current_group.variants:
                pending_odds.append(item.text)
                touch_group(item.line_number, item.raw)
            continue

        if item.kind == "range_description":
            meta = _parse_range_description(item.text)
            if meta is not None:
                meta.line_number = item.line_number
                if current_group is not None:
                    current_group.range_metadata.append(meta)
                    touch_group(item.line_number, item.raw)
                    note_ignored(item, "range_description (metadata only)")
                else:
                    note_ignored(item, "range_description without active group")
            else:
                note_ignored(item, "range_description")
            # Never resets active group.
            continue

        if item.kind == "top_level_category":
            finish_group()
            cat = _is_top_level_category(item.text) or "other"
            current_category = cat
            seen_categories.add(cat)
            note_ignored(item, "top_level_category")
            continue

        if item.kind == "card_count":
            count_match = _CARD_COUNT_RE.match(item.text)
            if count_match and current_group is not None:
                current_group.expected_card_count = int(count_match.group(1))
                touch_group(item.line_number, item.raw)
            else:
                note_ignored(item, "card_count without active group")
            continue

        if item.kind == "variant_heading":
            section = _is_variant_section(item.text)
            if current_group is None:
                result.warnings.append(
                    f"Variant section '{item.text}' without a checklist group"
                )
                note_ignored(item, "variant_heading without group")
                continue
            in_variant_section = True
            variant_type = section or "parallel"
            current_group.variant_section = variant_type
            current_group.source_heading = item.text
            touch_group(item.line_number, item.raw)
            if variant_type == "version":
                current_group.has_standard = False
            continue

        if item.kind == "card_row":
            in_variant_section = False
            pending_odds = []
            row = _parse_card_row(item.text)
            if row is not None and current_group is not None:
                current_group.card_rows.append(row)
                touch_group(item.line_number, item.raw)
            else:
                note_ignored(item, "card_row without active group")
            continue

        # Candidate group heading or variant / unknown line
        following = _next_meaningful(classified, idx + 1)
        eligible = group_eligibility(
            item,
            following=following,
            classified=classified,
            index=idx,
            xlsx_norms=xlsx_norms,
            aliases=aliases,
        )

        # Inside an open variant section, only break out for strong new-group signals.
        # Card-row lookahead alone must not promote version/parallel names into groups
        # (e.g. "NBA Champions Team" before FP-1 / FP-100 rows).
        strong_breakout = eligible in {
            "xlsx_name_match",
            "xlsx_alias_match",
            "xlsx_name_containment",
            "followed_by_card_count",
            "followed_by_variant_heading",
            "known_category_group",
        }

        if in_variant_section and current_group is not None and not strong_breakout:
            if item.kind in {"unknown", "variant_line", "group_heading"}:
                touch_group(item.line_number, item.raw)
                parsed = parse_variant_line(
                    item.text,
                    sort_order=len(current_group.variants),
                    variant_type=variant_type,
                )
                if parsed is not None:
                    if any(
                        v.name.casefold() == parsed.name.casefold()
                        for v in current_group.variants
                    ):
                        result.warnings.append(
                            f"Duplicate variant '{parsed.name}' in {current_group.name}"
                        )
                    else:
                        if pending_odds:
                            extra = "; ".join(pending_odds)
                            parsed.odds_text = (
                                f"{parsed.odds_text}; {extra}"
                                if parsed.odds_text
                                else extra
                            )
                            pending_odds = []
                        current_group.variants.append(parsed)
                else:
                    malformed_in_group += 1
                    result.warnings.append(
                        f"Skipped malformed variant line: {item.text}"
                    )
                continue

        if eligible and (not in_variant_section or strong_breakout):
            finish_group()
            cat = _is_category_and_group(item.text) or _infer_category_for_group(
                item.text, current_category
            )
            if cat in {"base", "autograph", "insert"}:
                seen_categories.add(cat)
            current_group = ParsedMasterGroup(
                name=item.text,
                category=cat,
                sort_order=group_order,
                source_heading=item.text,
                eligibility_reason=eligible,
            )
            touch_group(item.line_number, item.raw)
            group_order += 1
            in_variant_section = False
            continue

        # Not eligible — never promote to a group.
        if item.kind == "variant_line" and current_group is not None:
            if current_group.variant_section:
                touch_group(item.line_number, item.raw)
                parsed = parse_variant_line(
                    item.text,
                    sort_order=len(current_group.variants),
                    variant_type=current_group.variant_section or "parallel",
                )
                if parsed:
                    current_group.variants.append(parsed)
                else:
                    note_ignored(item, "unparseable variant_line")
            else:
                discard(item, "variant_line without open variant section")
            continue

        discard(
            item,
            "no positive group evidence"
            if item.kind == "unknown"
            else f"rejected {item.kind}",
        )

    finish_group()
    result.category_count = len(seen_categories) or len(
        {g.category for g in result.groups}
    )
    return result


def _infer_category_for_group(name: str, current: str) -> str:
    lower = name.casefold()
    if "autograph" in lower or "signatures" in lower or "signs" in lower:
        return "autograph"
    if lower in {"base set", "base"} or lower.startswith("base "):
        return "base"
    if current in {"base", "autograph", "insert"}:
        return current
    return "insert" if lower not in {"base set"} else "base"
