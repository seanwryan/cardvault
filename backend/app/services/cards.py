"""Card service — database operations for the Card resource."""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.models.card import Card, Sport
from app.models.collection import Collection
from app.schemas.card import CardCreate, CardUpdate
from app.services import checklist_link_repair
from app.services.collections import ensure_collection_id

SORT_FIELDS = {
    "recently_added": Card.created_at,
    "oldest_added": Card.created_at,
    "player_name": Card.player_name,
    "set_name": Card.set_name,
    "card_number": Card.card_number,
    "purchase_price": Card.purchase_price,
    "estimated_value": Card.estimated_value,
}

SEARCH_MAX_LIMIT = 200


def _apply_card_filters(
    stmt: Any,
    *,
    q: Optional[str] = None,
    collection_id: Optional[str] = None,
    unfiled: Optional[bool] = None,
    sport: Optional[Sport] = None,
    year: Optional[int] = None,
    manufacturer: Optional[str] = None,
    set_name: Optional[str] = None,
    player_name: Optional[str] = None,
    team: Optional[str] = None,
    condition: Optional[str] = None,
    storage_location: Optional[str] = None,
    favorite: Optional[bool] = None,
    for_trade: Optional[bool] = None,
    for_sale: Optional[bool] = None,
    wishlist: Optional[bool] = None,
    graded: Optional[bool] = None,
    rookie_card: Optional[bool] = None,
) -> Any:
    if collection_id is not None and unfiled is True:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot combine collection_id and unfiled=true",
        )

    if sport is not None:
        stmt = stmt.where(Card.sport == sport)
    if year is not None:
        stmt = stmt.where(Card.year == year)
    if manufacturer is not None:
        stmt = stmt.where(Card.manufacturer.ilike(f"%{manufacturer}%"))
    if set_name is not None:
        stmt = stmt.where(Card.set_name.ilike(f"%{set_name}%"))
    if player_name is not None:
        stmt = stmt.where(Card.player_name.ilike(f"%{player_name}%"))
    if team is not None:
        stmt = stmt.where(Card.team.ilike(f"%{team}%"))
    if condition is not None:
        stmt = stmt.where(Card.condition.ilike(f"%{condition}%"))
    if storage_location is not None:
        stmt = stmt.where(Card.storage_location.ilike(f"%{storage_location}%"))
    if favorite is not None:
        stmt = stmt.where(Card.favorite.is_(favorite))
    if for_trade is not None:
        stmt = stmt.where(Card.for_trade.is_(for_trade))
    if for_sale is not None:
        stmt = stmt.where(Card.for_sale.is_(for_sale))
    if wishlist is not None:
        stmt = stmt.where(Card.wishlist.is_(wishlist))
    if rookie_card is not None:
        stmt = stmt.where(Card.rookie_card.is_(rookie_card))
    if graded is True:
        stmt = stmt.where(
            and_(
                Card.grading_company.is_not(None),
                Card.grading_company != "",
                Card.grade.is_not(None),
                Card.grade != "",
            )
        )
    elif graded is False:
        stmt = stmt.where(
            or_(
                Card.grading_company.is_(None),
                Card.grading_company == "",
                Card.grade.is_(None),
                Card.grade == "",
            )
        )
    if collection_id is not None:
        stmt = stmt.where(Card.collection_id == collection_id)
    if unfiled is True:
        stmt = stmt.where(Card.collection_id.is_(None))

    if q is not None and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Card.player_name.ilike(pattern),
                Card.set_name.ilike(pattern),
                Card.team.ilike(pattern),
                Card.manufacturer.ilike(pattern),
                Card.card_number.ilike(pattern),
                Card.notes.ilike(pattern),
                Card.storage_location.ilike(pattern),
                Card.parallel.ilike(pattern),
            )
        )
    return stmt


def _apply_sort(stmt: Any, *, sort: str = "recently_added", order: str = "desc") -> Any:
    sort_key = (sort or "recently_added").lower()
    if sort_key not in SORT_FIELDS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported sort '{sort}'. Allowed: {', '.join(sorted(SORT_FIELDS))}",
        )
    column = SORT_FIELDS[sort_key]
    order_key = (order or "desc").lower()
    if order_key not in {"asc", "desc"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="order must be 'asc' or 'desc'",
        )

    # Convenience aliases with implied direction.
    if sort_key == "recently_added":
        return stmt.order_by(Card.created_at.desc(), Card.id.desc())
    if sort_key == "oldest_added":
        return stmt.order_by(Card.created_at.asc(), Card.id.asc())

    direction = column.asc() if order_key == "asc" else column.desc()
    return stmt.order_by(direction, Card.id.asc())


def list_cards(
    db: Session,
    *,
    sport: Optional[Sport] = None,
    player_name: Optional[str] = None,
    year: Optional[int] = None,
    team: Optional[str] = None,
    manufacturer: Optional[str] = None,
    rookie_card: Optional[bool] = None,
    collection_id: Optional[str] = None,
    unfiled: Optional[bool] = None,
    limit: int = 50,
    offset: int = 0,
) -> List[Card]:
    """Return cards matching optional filters, with pagination (legacy list)."""
    stmt = select(Card)
    stmt = _apply_card_filters(
        stmt,
        sport=sport,
        player_name=player_name,
        year=year,
        team=team,
        manufacturer=manufacturer,
        rookie_card=rookie_card,
        collection_id=collection_id,
        unfiled=unfiled,
    )
    stmt = stmt.order_by(Card.created_at.desc()).offset(offset).limit(limit)
    return list(db.scalars(stmt).all())


def search_cards(
    db: Session,
    *,
    q: Optional[str] = None,
    collection_id: Optional[str] = None,
    unfiled: Optional[bool] = None,
    sport: Optional[Sport] = None,
    year: Optional[int] = None,
    manufacturer: Optional[str] = None,
    set_name: Optional[str] = None,
    player_name: Optional[str] = None,
    team: Optional[str] = None,
    condition: Optional[str] = None,
    storage_location: Optional[str] = None,
    favorite: Optional[bool] = None,
    for_trade: Optional[bool] = None,
    for_sale: Optional[bool] = None,
    wishlist: Optional[bool] = None,
    graded: Optional[bool] = None,
    rookie_card: Optional[bool] = None,
    sort: str = "recently_added",
    order: str = "desc",
    limit: int = 50,
    offset: int = 0,
) -> Tuple[List[Card], int]:
    """Search and filter cards with total count."""
    limit = min(max(limit, 1), SEARCH_MAX_LIMIT)
    offset = max(offset, 0)

    filters = dict(
        q=q,
        collection_id=collection_id,
        unfiled=unfiled,
        sport=sport,
        year=year,
        manufacturer=manufacturer,
        set_name=set_name,
        player_name=player_name,
        team=team,
        condition=condition,
        storage_location=storage_location,
        favorite=favorite,
        for_trade=for_trade,
        for_sale=for_sale,
        wishlist=wishlist,
        graded=graded,
        rookie_card=rookie_card,
    )

    count_stmt = select(func.count()).select_from(Card)
    count_stmt = _apply_card_filters(count_stmt, **filters)
    total = int(db.scalar(count_stmt) or 0)

    stmt = select(Card)
    stmt = _apply_card_filters(stmt, **filters)
    stmt = _apply_sort(stmt, sort=sort, order=order)
    stmt = stmt.offset(offset).limit(limit)
    return list(db.scalars(stmt).all()), total


def get_card(db: Session, card_id: str) -> Card:
    """Fetch a single card by ID or raise 404."""
    card = db.get(Card, card_id)
    if card is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Card with id '{card_id}' not found",
        )
    return card


def _apply_create_valuation_defaults(payload: dict) -> dict:
    """Normalize valuation provenance on create."""
    data = dict(payload)

    if data.get("estimated_value") is None:
        data["valuation_source"] = None
        data["valuation_updated_at"] = None
        data["valuation_confidence"] = None
        data["valuation_is_manual"] = False
        return data

    if data.get("valuation_is_manual") is True:
        data["valuation_source"] = data.get("valuation_source")
        data["valuation_updated_at"] = data.get("valuation_updated_at") or datetime.now(
            timezone.utc
        )
        return data

    if data.get("valuation_source"):
        data["valuation_is_manual"] = False
        data["valuation_updated_at"] = data.get("valuation_updated_at") or datetime.now(
            timezone.utc
        )
    else:
        data["valuation_is_manual"] = True
        data["valuation_updated_at"] = data.get("valuation_updated_at") or datetime.now(
            timezone.utc
        )

    return data


def create_card(db: Session, card_in: CardCreate) -> Card:
    """Persist a new card and optionally link a checklist entry in one transaction."""
    ensure_collection_id(db, card_in.collection_id)
    payload = _apply_create_valuation_defaults(card_in.model_dump())
    checklist_entry_id = payload.pop("checklist_entry_id", None)

    if checklist_entry_id:
        from app.models.catalog import CatalogCard
        from app.models.card_set import CardSet

        checklist_card = db.get(CatalogCard, checklist_entry_id)
        if checklist_card is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Checklist entry not found",
            )
        if card_in.collection_id:
            collection = db.get(Collection, card_in.collection_id)
            if collection and collection.card_set_id:
                card_set = db.get(CardSet, collection.card_set_id)
                if (
                    card_set
                    and card_set.catalog_set_id
                    and checklist_card.catalog_set_id != card_set.catalog_set_id
                ):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Checklist entry does not belong to this collection's set",
                    )
        subset = (checklist_card.subset_name or checklist_card.subset or "").strip() or None
        if subset and not payload.get("subset"):
            payload["subset"] = subset
        parallel = (
            checklist_card.parallel_name or checklist_card.parallel or ""
        ).strip() or None
        if parallel and not payload.get("parallel"):
            payload["parallel"] = parallel
        if not payload.get("catalog_card_id") and checklist_card.source_record_id:
            payload["catalog_card_id"] = checklist_card.source_record_id
            payload["catalog_provider"] = payload.get("catalog_provider") or "local"

    card = Card(**payload)
    db.add(card)
    try:
        db.flush()
        if checklist_entry_id:
            checklist_link_repair.link_card_to_checklist_entry(
                db,
                card=card,
                checklist_entry_id=checklist_entry_id,
                match_method="exact_provider",
                is_manual=False,
                commit=False,
            )
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
    db.refresh(card)
    return card


def update_card(db: Session, card_id: str, card_in: CardUpdate) -> Card:
    """Apply a partial update to an existing card."""
    card = get_card(db, card_id)
    updates = card_in.model_dump(exclude_unset=True)

    if "collection_id" in updates:
        ensure_collection_id(db, updates["collection_id"])

    if "estimated_value" in updates:
        explicit_manual = updates.get("valuation_is_manual")
        has_provider_provenance = (
            explicit_manual is False and updates.get("valuation_source") is not None
        )
        if has_provider_provenance:
            updates["valuation_is_manual"] = False
            updates["valuation_updated_at"] = updates.get(
                "valuation_updated_at"
            ) or datetime.now(timezone.utc)
        elif explicit_manual is True or explicit_manual is None:
            updates["valuation_is_manual"] = True
            updates["valuation_updated_at"] = updates.get(
                "valuation_updated_at"
            ) or datetime.now(timezone.utc)

    for field, value in updates.items():
        setattr(card, field, value)

    db.add(card)
    db.commit()
    db.refresh(card)
    return card


def delete_card(db: Session, card_id: str) -> None:
    """Delete a card by ID or raise 404."""
    card = get_card(db, card_id)
    db.delete(card)
    db.commit()


EXPORT_HEADERS = [
    "id",
    "player_name",
    "year",
    "sport",
    "manufacturer",
    "set_name",
    "card_number",
    "team",
    "parallel",
    "quantity",
    "condition",
    "grading_company",
    "grade",
    "collection_name",
    "storage_location",
    "favorite",
    "for_trade",
    "for_sale",
    "wishlist",
    "purchase_date",
    "purchase_price",
    "estimated_value",
    "valuation_source",
    "valuation_updated_at",
    "notes",
    "catalog_provider",
    "catalog_card_id",
    "created_at",
    "updated_at",
]


def export_cards_csv(
    db: Session,
    **filters: Any,
) -> Tuple[str, int]:
    """Build a UTF-8 CSV export of matching cards. Returns (csv_text, row_count)."""
    sort = filters.pop("sort", "recently_added")
    order = filters.pop("order", "desc")

    all_cards: List[Card] = []
    offset = 0
    while True:
        page, total = search_cards(
            db,
            limit=SEARCH_MAX_LIMIT,
            offset=offset,
            sort=sort,
            order=order,
            **filters,
        )
        all_cards.extend(page)
        offset += SEARCH_MAX_LIMIT
        if offset >= total or not page:
            break

    collection_ids = {c.collection_id for c in all_cards if c.collection_id}
    names: Dict[str, str] = {}
    if collection_ids:
        rows = db.scalars(
            select(Collection).where(Collection.id.in_(collection_ids))
        ).all()
        names = {row.id: row.name for row in rows}

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=EXPORT_HEADERS, extrasaction="ignore")
    writer.writeheader()
    for card in all_cards:
        writer.writerow(
            {
                "id": card.id,
                "player_name": card.player_name,
                "year": card.year,
                "sport": card.sport.value if card.sport else "",
                "manufacturer": card.manufacturer,
                "set_name": card.set_name,
                "card_number": card.card_number,
                "team": card.team or "",
                "parallel": card.parallel or "",
                "quantity": card.quantity,
                "condition": card.condition or "",
                "grading_company": card.grading_company or "",
                "grade": card.grade or "",
                "collection_name": names.get(card.collection_id or "", ""),
                "storage_location": card.storage_location or "",
                "favorite": card.favorite,
                "for_trade": card.for_trade,
                "for_sale": card.for_sale,
                "wishlist": card.wishlist,
                "purchase_date": card.purchase_date.isoformat() if card.purchase_date else "",
                "purchase_price": str(card.purchase_price) if card.purchase_price is not None else "",
                "estimated_value": str(card.estimated_value)
                if card.estimated_value is not None
                else "",
                "valuation_source": card.valuation_source or "",
                "valuation_updated_at": card.valuation_updated_at.isoformat()
                if card.valuation_updated_at
                else "",
                "notes": card.notes or "",
                "catalog_provider": card.catalog_provider or "",
                "catalog_card_id": card.catalog_card_id or "",
                "created_at": card.created_at.isoformat() if card.created_at else "",
                "updated_at": card.updated_at.isoformat() if card.updated_at else "",
            }
        )
    return buffer.getvalue(), len(all_cards)
