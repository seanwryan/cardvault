"""Match master-list checklist groups to XLSX-recognized groups."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from app.services.master_list_parse import (
    ParsedMasterGroup,
    ParsedMasterList,
    normalize_group_name,
)


# Conservative aliases: master → xlsx (normalized)
_ALIASES: Dict[str, Set[str]] = {
    "hoops rookie signatures": {"rookie signatures", "hoops rookie signatures"},
    "rookie signatures": {"hoops rookie signatures", "rookie signatures"},
    "base highlights": {"highlights", "base highlights"},
    "highlights": {"base highlights", "highlights", "base - highlights"},
    "base - highlights": {"highlights", "base highlights"},
}


@dataclass
class XlsxGroupSummary:
    name: str
    category: Optional[str] = None
    card_count: int = 0
    card_numbers: Set[str] = field(default_factory=set)
    players: Set[str] = field(default_factory=set)
    prefixes: Set[str] = field(default_factory=set)


@dataclass
class GroupMatchResult:
    master_group: ParsedMasterGroup
    xlsx_group_name: Optional[str]
    confidence: str  # exact | high | review | unmatched
    match_method: Optional[str]
    rows_aligned: int = 0
    rows_total_master: int = 0
    rows_total_xlsx: int = 0
    variant_count: int = 0
    notes: List[str] = field(default_factory=list)


def _number_prefix(card_number: str) -> Optional[str]:
    text = (card_number or "").strip().upper()
    match = re.match(r"^([A-Z]{1,8})-", text)
    if match:
        return match.group(1)
    if re.fullmatch(r"\d+", text):
        return "NUM"
    return None


def build_xlsx_summaries(
    rows: Sequence[Dict[str, Any]],
) -> Dict[str, XlsxGroupSummary]:
    """Build summaries from checklist rows with subset/source_section labels.

    Each row dict should include: subset/subset_name, card_number, player_name,
    optional checklist_group (category).
    """
    by_name: Dict[str, XlsxGroupSummary] = {}
    for row in rows:
        label = (
            (row.get("subset_name") or row.get("subset") or row.get("source_section") or "")
            .strip()
            or "Base"
        )
        summary = by_name.get(label)
        if summary is None:
            summary = XlsxGroupSummary(
                name=label,
                category=row.get("checklist_group"),
            )
            by_name[label] = summary
        summary.card_count += 1
        number = str(row.get("card_number") or "").strip()
        if number:
            summary.card_numbers.add(number.casefold())
            prefix = _number_prefix(number)
            if prefix:
                summary.prefixes.add(prefix)
        player = str(row.get("player_name") or "").strip().casefold()
        if player:
            summary.players.add(player)
    return by_name


def _alias_hit(master_norm: str, xlsx_norm: str) -> bool:
    aliases = _ALIASES.get(master_norm, set())
    if xlsx_norm in aliases or master_norm in _ALIASES.get(xlsx_norm, set()):
        return True
    # Also check if one contains the other after stripping shared brand words
    for a, b in ((master_norm, xlsx_norm), (xlsx_norm, master_norm)):
        stripped = a
        for token in ("hoops", "topps", "nba"):
            stripped = re.sub(rf"\b{token}\b", " ", stripped)
        stripped = re.sub(r"\s+", " ", stripped).strip()
        if stripped and stripped == b:
            return True
        if stripped and (stripped in b or b in stripped) and min(len(stripped), len(b)) >= 6:
            return True
    return False


def _row_overlap(master: ParsedMasterGroup, xlsx: XlsxGroupSummary) -> Tuple[int, int]:
    if not master.card_rows:
        return 0, 0
    aligned = 0
    for row in master.card_rows:
        num = row.card_number.casefold()
        player = row.player_name.casefold()
        if num in xlsx.card_numbers or player in xlsx.players:
            aligned += 1
    return aligned, len(master.card_rows)


def _prefix_overlap(master: ParsedMasterGroup, xlsx: XlsxGroupSummary) -> bool:
    master_prefixes: Set[str] = set()
    for row in master.card_rows:
        prefix = _number_prefix(row.card_number)
        if prefix and prefix != "NUM":
            master_prefixes.add(prefix)
    if not master_prefixes or not xlsx.prefixes:
        return False
    return bool(master_prefixes & {p for p in xlsx.prefixes if p != "NUM"})


def match_master_to_xlsx(
    master: ParsedMasterList,
    xlsx_groups: Dict[str, XlsxGroupSummary],
) -> List[GroupMatchResult]:
    """Match each master-list group to at most one XLSX group.

    Never merges solely on weak fuzzy name similarity.
    """
    used_xlsx: Set[str] = set()
    results: List[GroupMatchResult] = []

    # Pass 1: exact normalized
    pending = list(master.groups)
    remaining: List[ParsedMasterGroup] = []

    def claim(
        mg: ParsedMasterGroup,
        xname: str,
        confidence: str,
        method: str,
        notes: Optional[List[str]] = None,
    ) -> GroupMatchResult:
        used_xlsx.add(xname)
        xlsx = xlsx_groups[xname]
        aligned, total_m = _row_overlap(mg, xlsx)
        return GroupMatchResult(
            master_group=mg,
            xlsx_group_name=xname,
            confidence=confidence,
            match_method=method,
            rows_aligned=aligned,
            rows_total_master=total_m or (mg.expected_card_count or 0),
            rows_total_xlsx=xlsx.card_count,
            variant_count=len(mg.variants),
            notes=notes or [],
        )

    for mg in pending:
        norm = normalize_group_name(mg.name)
        exact = None
        for xname in xlsx_groups:
            if xname in used_xlsx:
                continue
            if normalize_group_name(xname) == norm:
                exact = xname
                break
        if exact:
            results.append(claim(mg, exact, "exact", "exact_name"))
        else:
            remaining.append(mg)

    # Pass 2: alias / high confidence with supporting signals
    still: List[ParsedMasterGroup] = []
    for mg in remaining:
        norm = normalize_group_name(mg.name)
        candidates: List[Tuple[str, str, List[str]]] = []
        for xname, xlsx in xlsx_groups.items():
            if xname in used_xlsx:
                continue
            xnorm = normalize_group_name(xname)
            notes: List[str] = []
            method = None
            if _alias_hit(norm, xnorm):
                method = "alias"
                notes.append("alias")
            aligned, total_m = _row_overlap(mg, xlsx)
            prefix_ok = _prefix_overlap(mg, xlsx)
            count_ok = (
                mg.expected_card_count is not None
                and mg.expected_card_count == xlsx.card_count
            )
            if method is None and prefix_ok and (aligned > 0 or count_ok):
                method = "prefix_overlap"
                notes.append("prefix")
            if method is None and aligned >= 2 and total_m > 0 and aligned / total_m >= 0.5:
                method = "row_overlap"
                notes.append("row_overlap")
            if method is None:
                continue
            # Strengthen with count/rows
            confidence = "high"
            if method == "alias" and (prefix_ok or aligned > 0 or count_ok):
                confidence = "high"
            elif method == "alias" and not (prefix_ok or aligned or count_ok):
                confidence = "review"
            elif method in {"prefix_overlap", "row_overlap"} and not (
                count_ok or aligned >= max(2, total_m // 2)
            ):
                confidence = "review"
            if count_ok:
                notes.append("card_count")
            if aligned:
                notes.append(f"rows:{aligned}/{total_m}")
            candidates.append((xname, confidence, notes))

        if not candidates:
            still.append(mg)
            continue
        # Prefer high over review; prefer more notes
        candidates.sort(key=lambda c: (0 if c[1] == "high" else 1, -len(c[2]), c[0]))
        best = candidates[0]
        # Ambiguous: two high-confidence → review, don't auto-claim
        highs = [c for c in candidates if c[1] == "high"]
        if len(highs) > 1:
            results.append(
                GroupMatchResult(
                    master_group=mg,
                    xlsx_group_name=None,
                    confidence="review",
                    match_method="ambiguous",
                    variant_count=len(mg.variants),
                    notes=["Multiple XLSX candidates; needs review"],
                )
            )
            continue
        results.append(claim(mg, best[0], best[1], "alias" if "alias" in best[2] else "signal", best[2]))

    # Pass 3: unmatched
    for mg in still:
        results.append(
            GroupMatchResult(
                master_group=mg,
                xlsx_group_name=None,
                confidence="unmatched",
                match_method=None,
                rows_total_master=len(mg.card_rows) or (mg.expected_card_count or 0),
                variant_count=len(mg.variants),
                notes=["No XLSX match found"],
            )
        )

    return results
