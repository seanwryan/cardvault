"""Ensure checklist groups and Standard variants exist for a CardSet catalog."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import CatalogCard
from app.models.checklist_group import ChecklistGroup
from app.models.checklist_variant import ChecklistVariant


def subset_label(row: CatalogCard) -> str:
    return (
        (row.subset_name or row.subset or row.source_section or "").strip() or "Base"
    )


def ensure_groups_for_catalog(
    db: Session,
    *,
    card_set_id: str,
    catalog_set_id: str,
    create_standard: bool = True,
) -> List[ChecklistGroup]:
    """Create/update ChecklistGroup rows from catalog subset labels.

    When create_standard is True, each ordinary group gets a Standard variant
    if it does not already have one.
    """
    rows = list(
        db.scalars(
            select(CatalogCard).where(CatalogCard.catalog_set_id == catalog_set_id)
        ).all()
    )
    if not rows:
        return []

    ordered: Dict[str, Dict[str, Any]] = {}
    for row in sorted(
        rows,
        key=lambda r: (
            r.source_row if r.source_row is not None else 10**9,
            r.card_number or "",
            r.id,
        ),
    ):
        label = subset_label(row)
        if label not in ordered:
            ordered[label] = {
                "category": row.checklist_group or "other",
                "count": 0,
                "source_sheet": row.source_sheet,
                "source_heading": row.source_section or label,
                "sort_order": len(ordered),
            }
        ordered[label]["count"] += 1

    existing = {
        g.name: g
        for g in db.scalars(
            select(ChecklistGroup).where(ChecklistGroup.card_set_id == card_set_id)
        ).all()
    }

    groups: List[ChecklistGroup] = []
    for name, meta in ordered.items():
        group = existing.get(name)
        if group is None:
            group = ChecklistGroup(
                card_set_id=card_set_id,
                catalog_set_id=catalog_set_id,
                name=name,
                category=meta["category"],
                expected_card_count=meta["count"],
                sort_order=meta["sort_order"],
                has_standard=True,
                source="xlsx",
                source_sheet=meta["source_sheet"],
                source_heading=meta["source_heading"],
            )
            db.add(group)
            db.flush()
            existing[name] = group
        else:
            group.catalog_set_id = catalog_set_id
            group.expected_card_count = meta["count"]
            group.category = meta["category"] or group.category
            if group.source is None:
                group.source = "xlsx"
        groups.append(group)

        # Link catalog cards
        for row in rows:
            if subset_label(row) == name:
                row.checklist_group_id = group.id

        if create_standard and group.has_standard:
            ensure_standard_variant(db, group)

    db.flush()
    return groups


def ensure_standard_variant(db: Session, group: ChecklistGroup) -> Optional[ChecklistVariant]:
    if not group.has_standard:
        return None
    existing = db.scalars(
        select(ChecklistVariant).where(
            ChecklistVariant.checklist_group_id == group.id,
            ChecklistVariant.is_standard.is_(True),
        )
    ).first()
    if existing:
        return existing
    by_name = db.scalars(
        select(ChecklistVariant).where(
            ChecklistVariant.checklist_group_id == group.id,
            ChecklistVariant.name == "Standard",
        )
    ).first()
    if by_name:
        by_name.is_standard = True
        by_name.variant_type = "standard"
        return by_name
    variant = ChecklistVariant(
        card_set_id=group.card_set_id,
        checklist_group_id=group.id,
        name="Standard",
        variant_type="standard",
        serial_limit=None,
        one_of_one=False,
        is_standard=True,
        sort_order=0,
        source="xlsx",
    )
    db.add(variant)
    db.flush()
    return variant


def list_groups_for_set(db: Session, card_set_id: str) -> List[ChecklistGroup]:
    return list(
        db.scalars(
            select(ChecklistGroup)
            .where(ChecklistGroup.card_set_id == card_set_id)
            .order_by(ChecklistGroup.sort_order.asc(), ChecklistGroup.name.asc())
        ).all()
    )


def group_to_dict(group: ChecklistGroup, *, include_variants: bool = False) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "id": group.id,
        "card_set_id": group.card_set_id,
        "catalog_set_id": group.catalog_set_id,
        "name": group.name,
        "category": group.category,
        "expected_card_count": group.expected_card_count,
        "sort_order": group.sort_order,
        "has_standard": bool(group.has_standard),
        "source": group.source,
        "source_sheet": group.source_sheet,
        "source_heading": group.source_heading,
        "match_method": group.match_method,
        "match_confidence": group.match_confidence,
    }
    if include_variants:
        payload["variants"] = [variant_to_dict(v) for v in (group.variants or [])]
    return payload


def variant_to_dict(variant: ChecklistVariant) -> Dict[str, Any]:
    return {
        "id": variant.id,
        "card_set_id": variant.card_set_id,
        "checklist_group_id": variant.checklist_group_id,
        "name": variant.name,
        "variant_type": variant.variant_type,
        "serial_limit": variant.serial_limit,
        "one_of_one": bool(variant.one_of_one),
        "is_standard": bool(variant.is_standard),
        "sort_order": variant.sort_order,
        "source_heading": variant.source_heading,
        "raw_line": variant.raw_line,
        "odds_text": variant.odds_text,
        "source": variant.source,
    }
