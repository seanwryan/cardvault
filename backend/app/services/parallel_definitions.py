"""CRUD for set-scoped parallel definitions."""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.card_set import CardSet
from app.models.parallel_definition import ParallelDefinition
from app.services.parallel_definition_parse import parse_parallel_list


def get_card_set_or_404(db: Session, card_set_id: str) -> CardSet:
    card_set = db.get(CardSet, card_set_id)
    if card_set is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Card set not found",
        )
    return card_set


def list_parallel_definitions(db: Session, card_set_id: str) -> List[Dict[str, Any]]:
    get_card_set_or_404(db, card_set_id)
    rows = list(
        db.scalars(
            select(ParallelDefinition)
            .where(ParallelDefinition.card_set_id == card_set_id)
            .order_by(ParallelDefinition.sort_order.asc(), ParallelDefinition.name.asc())
        ).all()
    )
    return [_to_dict(row) for row in rows]


def preview_parallel_definitions(text: str) -> Dict[str, Any]:
    parsed = parse_parallel_list(text)
    return {
        "count": len(parsed),
        "items": [
            {
                "name": item.name,
                "serial_limit": item.serial_limit,
                "one_of_one": item.one_of_one,
                "sort_order": item.sort_order,
                "raw_line": item.raw_line,
            }
            for item in parsed
        ],
    }


def import_parallel_definitions(
    db: Session,
    card_set_id: str,
    text: str,
    *,
    replace: bool = True,
) -> Dict[str, Any]:
    get_card_set_or_404(db, card_set_id)
    parsed = parse_parallel_list(text)
    if not parsed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No parallel definitions found in the pasted text.",
        )

    if replace:
        db.execute(
            delete(ParallelDefinition).where(
                ParallelDefinition.card_set_id == card_set_id
            )
        )
        db.flush()

    existing = {
        row.name.casefold(): row
        for row in db.scalars(
            select(ParallelDefinition).where(
                ParallelDefinition.card_set_id == card_set_id
            )
        ).all()
    }

    created = 0
    for item in parsed:
        key = item.name.casefold()
        if key in existing:
            row = existing[key]
            row.serial_limit = item.serial_limit
            row.one_of_one = item.one_of_one
            row.sort_order = item.sort_order
            row.raw_line = item.raw_line
            continue
        row = ParallelDefinition(
            card_set_id=card_set_id,
            name=item.name,
            serial_limit=item.serial_limit,
            one_of_one=item.one_of_one,
            sort_order=item.sort_order,
            raw_line=item.raw_line,
        )
        db.add(row)
        existing[key] = row
        created += 1

    db.commit()
    items = list_parallel_definitions(db, card_set_id)

    # Also materialize onto Base Set checklist variants when groups exist.
    try:
        from app.services import checklist_groups as groups_service
        from app.models.checklist_group import ChecklistGroup
        from app.models.checklist_variant import ChecklistVariant

        card_set = get_card_set_or_404(db, card_set_id)
        if card_set.catalog_set_id:
            groups_service.ensure_groups_for_catalog(
                db,
                card_set_id=card_set_id,
                catalog_set_id=card_set.catalog_set_id,
                create_standard=True,
            )
        base = db.scalars(
            select(ChecklistGroup).where(
                ChecklistGroup.card_set_id == card_set_id,
                ChecklistGroup.name.in_(("Base Set", "Base")),
            )
        ).first()
        if base is None:
            base = db.scalars(
                select(ChecklistGroup)
                .where(ChecklistGroup.card_set_id == card_set_id)
                .order_by(ChecklistGroup.sort_order.asc())
            ).first()
        if base is not None:
            existing_v = {
                v.name.casefold(): v
                for v in db.scalars(
                    select(ChecklistVariant).where(
                        ChecklistVariant.checklist_group_id == base.id
                    )
                ).all()
            }
            order = max((v.sort_order for v in existing_v.values()), default=0)
            for item in items:
                key = item["name"].casefold()
                if key in existing_v:
                    row = existing_v[key]
                    row.serial_limit = item["serial_limit"]
                    row.one_of_one = item["one_of_one"]
                    row.raw_line = item.get("raw_line")
                    continue
                order += 1
                db.add(
                    ChecklistVariant(
                        card_set_id=card_set_id,
                        checklist_group_id=base.id,
                        name=item["name"],
                        variant_type="parallel",
                        serial_limit=item["serial_limit"],
                        one_of_one=item["one_of_one"],
                        is_standard=False,
                        sort_order=order,
                        raw_line=item.get("raw_line"),
                        source="parallel_definitions",
                    )
                )
            db.commit()
            items = list_parallel_definitions(db, card_set_id)
    except Exception:
        pass

    return {
        "card_set_id": card_set_id,
        "imported_count": len(items),
        "created_count": created,
        "replaced": replace,
        "items": items,
    }


def _to_dict(row: ParallelDefinition) -> Dict[str, Any]:
    return {
        "id": row.id,
        "card_set_id": row.card_set_id,
        "name": row.name,
        "serial_limit": row.serial_limit,
        "one_of_one": bool(row.one_of_one),
        "sort_order": row.sort_order,
        "raw_line": row.raw_line,
    }
