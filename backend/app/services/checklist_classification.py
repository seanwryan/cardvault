"""Centralized checklist card classification and normalization."""

from __future__ import annotations

from typing import Optional, Tuple

from app.models.catalog import CatalogCard
from app.services import provider_cache

BASE_SUBSET_NAMES = frozenset(
    {
        "",
        "base",
        "base set",
        "main",
        "main set",
        "checklist",
        "base checklist",
    }
)


def normalize_text(value: Optional[str]) -> str:
    return provider_cache.normalize_query(value or "")


def normalize_number(value: Optional[str]) -> str:
    return provider_cache.normalize_card_number(value or "")


def classify_checklist_group(
    *,
    subset: Optional[str],
    parallel: Optional[str],
) -> str:
    """Return base | insert | parallel | other."""
    parallel_name = (parallel or "").strip()
    subset_name = (subset or "").strip()
    subset_norm = normalize_text(subset_name)

    if parallel_name:
        return "parallel"
    if subset_norm in BASE_SUBSET_NAMES:
        return "base"
    # Topps-style base subsections: "Base - Highlights", "Base - All-Stars"
    if subset_norm.startswith("base -") or subset_norm.startswith("base:"):
        return "base"
    if subset_name:
        return "insert"
    return "other"


def classification_fields(
    *,
    card_number: Optional[str],
    player_name: Optional[str],
    team: Optional[str],
    subset: Optional[str],
    parallel: Optional[str],
) -> dict:
    subset_raw = (subset or "").strip() or None
    parallel_raw = (parallel or "").strip() or None
    return {
        "checklist_group": classify_checklist_group(
            subset=subset_raw, parallel=parallel_raw
        ),
        "subset_name": subset_raw,
        "parallel_name": parallel_raw,
        "card_number_normalized": normalize_number(card_number) or None,
        "player_normalized": normalize_text(player_name) or None,
        "team_normalized": normalize_text(team) or None,
    }


def apply_classification(row: CatalogCard) -> CatalogCard:
    fields = classification_fields(
        card_number=row.card_number,
        player_name=row.player_name,
        team=row.team,
        subset=row.subset,
        parallel=row.parallel,
    )
    for key, value in fields.items():
        setattr(row, key, value)
    return row


def identity_key(
    *,
    card_number: Optional[str],
    subset: Optional[str],
    parallel: Optional[str],
) -> Tuple[str, str, str]:
    return (
        normalize_number(card_number),
        normalize_text(subset),
        normalize_text(parallel),
    )
