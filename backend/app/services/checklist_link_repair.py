"""Suggest and repair links between owned cards and checklist entries."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.card import Card
from app.models.card_set import CardSet
from app.models.catalog import CatalogCard
from app.models.checklist_link import CardChecklistLink
from app.models.collection import Collection
from app.services.checklist_classification import normalize_number, normalize_text


def _collection_for_card(db: Session, card: Card) -> Optional[Collection]:
    if not card.collection_id:
        return None
    return db.get(Collection, card.collection_id)


def _card_set_for_collection(db: Session, collection: Collection) -> Optional[CardSet]:
    if not collection.card_set_id:
        return None
    return db.get(CardSet, collection.card_set_id)


def _checklist_rows(db: Session, catalog_set_id: str) -> List[CatalogCard]:
    return list(
        db.scalars(
            select(CatalogCard).where(CatalogCard.catalog_set_id == catalog_set_id)
        ).all()
    )


def _serialize_entry(row: CatalogCard) -> Dict[str, Any]:
    subset = (row.subset_name or row.subset or "").strip() or None
    return {
        "checklist_entry_id": row.id,
        "card_number": row.card_number,
        "player_name": row.player_name,
        "team": row.team,
        "subset": subset,
        "subset_name": subset,
        "parallel": (row.parallel_name or row.parallel or "").strip() or None,
        "checklist_group": row.checklist_group,
        "source_record_id": row.source_record_id,
    }


def suggest_match_for_card(db: Session, card: Card) -> Dict[str, Any]:
    """Suggest a checklist match using safe precedence (never player-only)."""
    collection = _collection_for_card(db, card)
    if collection is None:
        return {
            "status": "unavailable",
            "reason": "Card is not in a collection",
            "match": None,
            "candidates": [],
        }
    card_set = _card_set_for_collection(db, collection)
    if card_set is None or not card_set.catalog_set_id:
        return {
            "status": "unavailable",
            "reason": "Collection has no imported checklist",
            "match": None,
            "candidates": [],
        }

    existing = db.scalars(
        select(CardChecklistLink).where(CardChecklistLink.card_id == card.id)
    ).first()
    if existing:
        linked = db.get(CatalogCard, existing.catalog_card_id)
        return {
            "status": "linked",
            "reason": None,
            "match": _serialize_entry(linked) if linked else None,
            "candidates": [],
            "link": {
                "checklist_entry_id": existing.catalog_card_id,
                "match_method": existing.match_method,
                "is_manual": existing.is_manual,
            },
        }

    rows = _checklist_rows(db, card_set.catalog_set_id)
    number = normalize_number(card.card_number)
    subset = normalize_text(card.subset)
    player = normalize_text(card.player_name)

    if subset:
        by_number_subset = [
            row
            for row in rows
            if normalize_number(row.card_number) == number
            and normalize_text(row.subset_name or row.subset) == subset
            and number
        ]
        if len(by_number_subset) == 1:
            return {
                "status": "suggested",
                "reason": "exact_number_subset",
                "match": _serialize_entry(by_number_subset[0]),
                "candidates": [],
                "confidence": "high",
            }
        if len(by_number_subset) > 1:
            return {
                "status": "ambiguous",
                "reason": "exact_number_subset",
                "match": None,
                "candidates": [_serialize_entry(row) for row in by_number_subset],
                "confidence": "low",
            }

    by_number = [
        row for row in rows if number and normalize_number(row.card_number) == number
    ]
    if len(by_number) == 1:
        return {
            "status": "suggested",
            "reason": "unique_number",
            "match": _serialize_entry(by_number[0]),
            "candidates": [],
            "confidence": "high",
        }
    if len(by_number) > 1:
        by_number_player = [
            row
            for row in by_number
            if normalize_text(row.player_name) == player and player
        ]
        if len(by_number_player) == 1:
            return {
                "status": "suggested",
                "reason": "number_player",
                "match": _serialize_entry(by_number_player[0]),
                "candidates": [],
                "confidence": "medium",
            }
        return {
            "status": "ambiguous",
            "reason": "number_not_unique",
            "match": None,
            "candidates": [_serialize_entry(row) for row in by_number],
            "confidence": "low",
        }

    return {
        "status": "none",
        "reason": "no_match",
        "match": None,
        "candidates": [],
        "confidence": "none",
    }


def link_card_to_checklist_entry(
    db: Session,
    *,
    card: Card,
    checklist_entry_id: str,
    match_method: str = "manual",
    is_manual: bool = True,
    commit: bool = True,
) -> CardChecklistLink:
    collection = _collection_for_card(db, card)
    if collection is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Card must belong to a collection to link a checklist entry",
        )
    card_set = _card_set_for_collection(db, collection)
    if card_set is None or not card_set.catalog_set_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Collection has no imported checklist",
        )

    checklist_card = db.get(CatalogCard, checklist_entry_id)
    if checklist_card is None or checklist_card.catalog_set_id != card_set.catalog_set_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Checklist entry not found for this set",
        )

    # Preserve subset from authoritative checklist identity when empty.
    subset = (checklist_card.subset_name or checklist_card.subset or "").strip() or None
    if subset and not (card.subset or "").strip():
        card.subset = subset
    if not (card.parallel or "").strip():
        parallel = (checklist_card.parallel_name or checklist_card.parallel or "").strip()
        card.parallel = parallel or None
    if checklist_card.source_record_id and not card.catalog_card_id:
        card.catalog_card_id = checklist_card.source_record_id
        card.catalog_provider = card.catalog_provider or card_set.provider or "local"

    existing = db.scalars(
        select(CardChecklistLink).where(CardChecklistLink.card_id == card.id)
    ).first()
    if existing:
        existing.catalog_card_id = checklist_entry_id
        existing.collection_id = collection.id
        existing.match_method = match_method
        existing.is_manual = is_manual
        link = existing
    else:
        link = CardChecklistLink(
            card_id=card.id,
            catalog_card_id=checklist_entry_id,
            collection_id=collection.id,
            match_method=match_method,
            is_manual=is_manual,
        )
        db.add(link)

    db.add(card)
    if commit:
        db.commit()
        db.refresh(link)
    else:
        db.flush()
    return link


def suggest_match_for_identity(
    db: Session,
    *,
    collection_id: str,
    card_number: str,
    subset: Optional[str] = None,
    player_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Suggest a checklist match for unsaved form values (never player-only)."""
    collection = db.get(Collection, collection_id)
    if collection is None:
        raise HTTPException(status_code=404, detail="Collection not found")
    card_set = _card_set_for_collection(db, collection)
    if card_set is None or not card_set.catalog_set_id:
        return {
            "status": "unavailable",
            "reason": "Collection has no imported checklist",
            "match": None,
            "candidates": [],
        }

    rows = _checklist_rows(db, card_set.catalog_set_id)
    number = normalize_number(card_number)
    subset_norm = normalize_text(subset)
    player = normalize_text(player_name)

    # Only use number+subset when the user provided a subset.
    if subset_norm:
        by_number_subset = [
            row
            for row in rows
            if normalize_number(row.card_number) == number
            and normalize_text(row.subset_name or row.subset) == subset_norm
            and number
        ]
        if len(by_number_subset) == 1:
            return {
                "status": "suggested",
                "reason": "exact_number_subset",
                "match": _serialize_entry(by_number_subset[0]),
                "candidates": [],
                "confidence": "high",
            }
        if len(by_number_subset) > 1:
            return {
                "status": "ambiguous",
                "reason": "exact_number_subset",
                "match": None,
                "candidates": [_serialize_entry(row) for row in by_number_subset],
                "confidence": "low",
            }

    by_number = [
        row for row in rows if number and normalize_number(row.card_number) == number
    ]
    if len(by_number) == 1:
        return {
            "status": "suggested",
            "reason": "unique_number",
            "match": _serialize_entry(by_number[0]),
            "candidates": [],
            "confidence": "high",
        }
    if len(by_number) > 1:
        by_number_player = [
            row
            for row in by_number
            if normalize_text(row.player_name) == player and player
        ]
        if len(by_number_player) == 1:
            return {
                "status": "suggested",
                "reason": "number_player",
                "match": _serialize_entry(by_number_player[0]),
                "candidates": [],
                "confidence": "medium",
            }
        return {
            "status": "ambiguous",
            "reason": "number_not_unique",
            "match": None,
            "candidates": [_serialize_entry(row) for row in by_number],
            "confidence": "low",
        }

    return {
        "status": "none",
        "reason": "no_match",
        "match": None,
        "candidates": [],
        "confidence": "none",
    }


def auto_repair_card(db: Session, card_id: str) -> Dict[str, Any]:
    card = db.get(Card, card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Card not found")

    suggestion = suggest_match_for_card(db, card)
    if suggestion["status"] == "linked":
        return suggestion
    if suggestion["status"] == "suggested" and suggestion.get("confidence") == "high":
        match = suggestion["match"]
        link_card_to_checklist_entry(
            db,
            card=card,
            checklist_entry_id=match["checklist_entry_id"],
            match_method=suggestion.get("reason") or "exact_number",
            is_manual=False,
            commit=True,
        )
        suggestion = suggest_match_for_card(db, card)
        suggestion["repaired"] = True
        return suggestion

    suggestion["repaired"] = False
    return suggestion
