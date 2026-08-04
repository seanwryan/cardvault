"""Re-run local checklist metadata inference without external calls."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Set

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.card_set import CardSet
from app.models.catalog import CatalogCard
from app.models.checklist_link import CardChecklistLink
from app.services import card_set_enrichment as enrichment_service
from app.services.checklist_classification import classification_fields
from app.services.checklist_metadata_inference import (
    apply_inference_to_mapping,
    infer_row_metadata,
)


FLAG_FIELDS = (
    "rookie_card",
    "autograph",
    "memorabilia",
    "is_numbered",
)


def _locked_fields(row: CatalogCard) -> Set[str]:
    raw = row.metadata_manual_overrides
    if not raw:
        return set()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return set()
    if isinstance(data, list):
        return {str(item) for item in data}
    if isinstance(data, dict):
        return {str(k) for k, v in data.items() if v}
    return set()


def _raw_values(row: CatalogCard) -> Dict[str, Optional[str]]:
    if not row.raw_source_values:
        return {}
    try:
        data = json.loads(row.raw_source_values)
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): (None if v is None else str(v)) for k, v in data.items()}


def reanalyze_card_set_checklist(db: Session, card_set_id: str) -> Dict[str, Any]:
    """Re-infer metadata on stored catalog rows. Preserves IDs and links."""
    card_set = enrichment_service.get_card_set_or_404(db, card_set_id)
    if not card_set.catalog_set_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Import a checklist before reanalyzing.",
        )

    rows = list(
        db.scalars(
            select(CatalogCard).where(CatalogCard.catalog_set_id == card_set.catalog_set_id)
        ).all()
    )
    row_ids = [r.id for r in rows]
    link_count_before = 0
    if row_ids:
        link_count_before = int(
            db.scalar(
                select(func.count())
                .select_from(CardChecklistLink)
                .where(CardChecklistLink.catalog_card_id.in_(row_ids))
            )
            or 0
        )

    unchanged = 0
    rookie_added = 0
    autograph_confirmed = 0
    memorabilia_added = 0
    numbered_added = 0
    review_rows = 0
    changed_ids: List[str] = []

    for row in rows:
        locked = _locked_fields(row)
        raw = _raw_values(row)
        before = {
            "rookie_card": bool(row.rookie_card),
            "autograph": bool(row.autograph),
            "memorabilia": bool(row.memorabilia),
            "is_numbered": bool(row.is_numbered),
            "serial_number_limit": row.serial_number_limit,
            "print_run_text": row.print_run_text,
            "insert_name": row.insert_name,
            "card_type": row.card_type,
            "checklist_group": row.checklist_group,
            "subset_name": row.subset_name,
            "parallel_name": row.parallel_name,
        }
        inferred = infer_row_metadata(
            card_number=row.card_number,
            player_name=row.player_name,
            team=row.team,
            subset=row.subset,
            parallel=row.parallel,
            variation=row.variation,
            notes=row.notes,
            source_section=row.source_section or row.subset,
            source_sheet=row.source_sheet,
            column_values={
                "rookie_card": raw.get("Rookie") or raw.get("RC") or raw.get("rookie"),
                "autograph": raw.get("Auto") or raw.get("Autograph"),
                "memorabilia": raw.get("Memorabilia") or raw.get("Relic"),
                "print_run": raw.get("Print Run") or raw.get("Numbered To"),
                "notes": row.notes,
                "parallel": row.parallel,
                "variation": row.variation,
            },
        )
        updates = apply_inference_to_mapping(inferred, locked_fields=locked)
        class_fields = classification_fields(
            card_number=row.card_number,
            player_name=row.player_name,
            team=row.team,
            subset=row.subset,
            parallel=row.parallel or updates.get("parallel_name"),
        )
        for key, value in class_fields.items():
            if key in locked:
                continue
            # Do not clobber an existing explicit group with a weaker default unless empty.
            if getattr(row, key, None) in (None, "") and value is not None:
                updates.setdefault(key, value)

        row_changed = False
        for key, value in updates.items():
            if key in locked:
                continue
            if value is None:
                continue
            current = getattr(row, key, None)
            if key in FLAG_FIELDS:
                if bool(current) == bool(value):
                    continue
                # Never clear a true flag on reanalysis unless explicitly inferred False.
                if bool(current) and value is False:
                    continue
                if not bool(current) and bool(value):
                    setattr(row, key, True)
                    row_changed = True
                    if key == "rookie_card":
                        rookie_added += 1
                    elif key == "autograph":
                        autograph_confirmed += 1
                    elif key == "memorabilia":
                        memorabilia_added += 1
                    elif key == "is_numbered":
                        numbered_added += 1
                continue
            if current != value:
                setattr(row, key, value)
                row_changed = True

        if inferred.warnings:
            review_rows += 1

        if row_changed:
            changed_ids.append(row.id)
            db.add(row)
        else:
            unchanged += 1

    db.commit()

    link_count_after = 0
    if row_ids:
        link_count_after = int(
            db.scalar(
                select(func.count())
                .select_from(CardChecklistLink)
                .where(CardChecklistLink.catalog_card_id.in_(row_ids))
            )
            or 0
        )

    return {
        "card_set_id": card_set.id,
        "catalog_set_id": card_set.catalog_set_id,
        "message": "Checklist reanalyzed",
        "unchanged": unchanged,
        "changed": len(changed_ids),
        "rookie_labels_added": rookie_added,
        "autograph_labels_confirmed": autograph_confirmed,
        "memorabilia_labels_added": memorabilia_added,
        "numbered_labels_added": numbered_added,
        "links_before": int(link_count_before or 0),
        "links_after": int(link_count_after or 0),
        "links_broken": max(int(link_count_before or 0) - int(link_count_after or 0), 0),
        "rows_require_review": review_rows,
        "summary_lines": [
            f"{unchanged} cards unchanged",
            f"{rookie_added} rookie labels added",
            f"{autograph_confirmed} autograph labels confirmed",
            f"{max(int(link_count_before or 0) - int(link_count_after or 0), 0)} card links broken",
            f"{review_rows} rows require review",
        ],
    }
