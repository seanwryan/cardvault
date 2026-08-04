"""CRUD for group-scoped checklist variants."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.card_set import CardSet
from app.models.checklist_group import ChecklistGroup
from app.models.checklist_variant import ChecklistVariant
from app.services.checklist_groups import (
    ensure_standard_variant,
    group_to_dict,
    list_groups_for_set,
    variant_to_dict,
)


def get_card_set_or_404(db: Session, card_set_id: str) -> CardSet:
    card_set = db.get(CardSet, card_set_id)
    if card_set is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Card set not found")
    return card_set


def get_group_or_404(db: Session, card_set_id: str, group_id: str) -> ChecklistGroup:
    group = db.get(ChecklistGroup, group_id)
    if group is None or group.card_set_id != card_set_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Checklist group not found",
        )
    return group


def list_variants(db: Session, card_set_id: str, group_id: str) -> List[Dict[str, Any]]:
    get_group_or_404(db, card_set_id, group_id)
    rows = list(
        db.scalars(
            select(ChecklistVariant)
            .where(ChecklistVariant.checklist_group_id == group_id)
            .order_by(ChecklistVariant.sort_order.asc(), ChecklistVariant.name.asc())
        ).all()
    )
    return [variant_to_dict(row) for row in rows]


def list_all_groups_with_variants(db: Session, card_set_id: str) -> List[Dict[str, Any]]:
    get_card_set_or_404(db, card_set_id)
    groups = list_groups_for_set(db, card_set_id)
    result = []
    for group in groups:
        variants = list(
            db.scalars(
                select(ChecklistVariant)
                .where(ChecklistVariant.checklist_group_id == group.id)
                .order_by(ChecklistVariant.sort_order.asc(), ChecklistVariant.name.asc())
            ).all()
        )
        payload = group_to_dict(group)
        payload["variants"] = [variant_to_dict(v) for v in variants]
        result.append(payload)
    return result


def create_variant(
    db: Session,
    card_set_id: str,
    group_id: str,
    *,
    name: str,
    variant_type: str = "parallel",
    serial_limit: Optional[int] = None,
    one_of_one: bool = False,
    is_standard: bool = False,
    sort_order: Optional[int] = None,
) -> Dict[str, Any]:
    group = get_group_or_404(db, card_set_id, group_id)
    cleaned = (name or "").strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Variant name is required")
    existing = db.scalars(
        select(ChecklistVariant).where(
            ChecklistVariant.checklist_group_id == group_id,
            ChecklistVariant.name == cleaned,
        )
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Variant name already exists in this group")

    if is_standard:
        for row in db.scalars(
            select(ChecklistVariant).where(
                ChecklistVariant.checklist_group_id == group_id,
                ChecklistVariant.is_standard.is_(True),
            )
        ).all():
            row.is_standard = False
        group.has_standard = True
        variant_type = "standard"

    order = sort_order
    if order is None:
        order = (
            db.scalars(
                select(ChecklistVariant)
                .where(ChecklistVariant.checklist_group_id == group_id)
                .order_by(ChecklistVariant.sort_order.desc())
            ).first()
            or ChecklistVariant(sort_order=-1)
        ).sort_order + 1

    variant = ChecklistVariant(
        card_set_id=card_set_id,
        checklist_group_id=group_id,
        name=cleaned,
        variant_type=variant_type,
        serial_limit=1 if one_of_one else serial_limit,
        one_of_one=bool(one_of_one or serial_limit == 1),
        is_standard=bool(is_standard),
        sort_order=order,
        source="manual",
    )
    db.add(variant)
    db.commit()
    db.refresh(variant)
    return variant_to_dict(variant)


def update_variant(
    db: Session,
    variant_id: str,
    *,
    name: Optional[str] = None,
    variant_type: Optional[str] = None,
    serial_limit: Optional[int] = None,
    one_of_one: Optional[bool] = None,
    is_standard: Optional[bool] = None,
    sort_order: Optional[int] = None,
    clear_serial_limit: bool = False,
) -> Dict[str, Any]:
    variant = db.get(ChecklistVariant, variant_id)
    if variant is None:
        raise HTTPException(status_code=404, detail="Checklist variant not found")
    if name is not None:
        cleaned = name.strip()
        if not cleaned:
            raise HTTPException(status_code=400, detail="Variant name is required")
        clash = db.scalars(
            select(ChecklistVariant).where(
                ChecklistVariant.checklist_group_id == variant.checklist_group_id,
                ChecklistVariant.name == cleaned,
                ChecklistVariant.id != variant.id,
            )
        ).first()
        if clash:
            raise HTTPException(status_code=400, detail="Variant name already exists in this group")
        variant.name = cleaned
    if variant_type is not None:
        variant.variant_type = variant_type
    if clear_serial_limit:
        variant.serial_limit = None
    elif serial_limit is not None:
        variant.serial_limit = serial_limit
    if one_of_one is not None:
        variant.one_of_one = one_of_one
        if one_of_one:
            variant.serial_limit = 1
    if is_standard is not None:
        if is_standard:
            for row in db.scalars(
                select(ChecklistVariant).where(
                    ChecklistVariant.checklist_group_id == variant.checklist_group_id,
                    ChecklistVariant.is_standard.is_(True),
                    ChecklistVariant.id != variant.id,
                )
            ).all():
                row.is_standard = False
            variant.is_standard = True
            variant.variant_type = "standard"
            group = db.get(ChecklistGroup, variant.checklist_group_id)
            if group:
                group.has_standard = True
        else:
            variant.is_standard = False
    if sort_order is not None:
        variant.sort_order = sort_order
    db.commit()
    db.refresh(variant)
    return variant_to_dict(variant)


def delete_variant(db: Session, variant_id: str) -> Dict[str, Any]:
    from app.models.card import Card

    variant = db.get(ChecklistVariant, variant_id)
    if variant is None:
        raise HTTPException(status_code=404, detail="Checklist variant not found")
    in_use = db.scalars(
        select(Card.id).where(Card.checklist_variant_id == variant_id).limit(1)
    ).first()
    if in_use:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete a variant that is referenced by owned cards",
        )
    group_id = variant.checklist_group_id
    was_standard = variant.is_standard
    db.delete(variant)
    db.flush()
    if was_standard:
        group = db.get(ChecklistGroup, group_id)
        if group and group.has_standard:
            ensure_standard_variant(db, group)
    db.commit()
    return {"deleted": True, "id": variant_id}


def resolve_variant_for_entry(
    db: Session,
    entry_catalog_card_id: str,
    *,
    parallel_name: Optional[str] = None,
    checklist_variant_id: Optional[str] = None,
) -> Optional[ChecklistVariant]:
    """Resolve the checklist variant for an owned copy of a checklist entry."""
    from app.models.catalog import CatalogCard

    entry = db.get(CatalogCard, entry_catalog_card_id)
    if entry is None:
        return None
    if checklist_variant_id:
        variant = db.get(ChecklistVariant, checklist_variant_id)
        if (
            variant
            and entry.checklist_group_id
            and variant.checklist_group_id == entry.checklist_group_id
        ):
            return variant
        if variant and not entry.checklist_group_id:
            return variant

    group_id = entry.checklist_group_id
    if not group_id:
        return None

    name = (parallel_name or "").strip()
    if not name:
        return db.scalars(
            select(ChecklistVariant).where(
                ChecklistVariant.checklist_group_id == group_id,
                ChecklistVariant.is_standard.is_(True),
            )
        ).first() or db.scalars(
            select(ChecklistVariant).where(
                ChecklistVariant.checklist_group_id == group_id,
                ChecklistVariant.name == "Standard",
            )
        ).first()

    return db.scalars(
        select(ChecklistVariant).where(
            ChecklistVariant.checklist_group_id == group_id,
            ChecklistVariant.name == name,
        )
    ).first()
