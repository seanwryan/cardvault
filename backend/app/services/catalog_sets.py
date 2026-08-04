"""Local catalog set listing and card browsing."""

from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.card import Sport
from app.models.catalog import CatalogCard, CatalogSet
from app.schemas.catalog_import import CatalogSetCardResponse, CatalogSetResponse


def list_catalog_sets(
    db: Session,
    *,
    sport: Optional[Sport] = None,
    season: Optional[str] = None,
    manufacturer: Optional[str] = None,
    product_name: Optional[str] = None,
) -> List[CatalogSetResponse]:
    """List imported catalog sets with card counts."""
    count_subq = (
        select(CatalogCard.catalog_set_id, func.count().label("card_count"))
        .group_by(CatalogCard.catalog_set_id)
        .subquery()
    )

    stmt = (
        select(CatalogSet, func.coalesce(count_subq.c.card_count, 0))
        .outerjoin(count_subq, CatalogSet.id == count_subq.c.catalog_set_id)
        .order_by(CatalogSet.season.desc(), CatalogSet.product_name.asc())
    )

    if sport is not None:
        stmt = stmt.where(CatalogSet.sport == sport)
    if season is not None:
        stmt = stmt.where(CatalogSet.season.ilike(f"%{season}%"))
    if manufacturer is not None:
        stmt = stmt.where(CatalogSet.manufacturer.ilike(f"%{manufacturer}%"))
    if product_name is not None:
        stmt = stmt.where(CatalogSet.product_name.ilike(f"%{product_name}%"))

    results: List[CatalogSetResponse] = []
    for catalog_set, card_count in db.execute(stmt).all():
        payload = CatalogSetResponse.model_validate(catalog_set)
        payload.card_count = int(card_count)
        results.append(payload)
    return results


def get_catalog_set(db: Session, set_id: str) -> CatalogSetResponse:
    """Return one catalog set with card count."""
    catalog_set = db.get(CatalogSet, set_id)
    if catalog_set is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Catalog set '{set_id}' not found",
        )
    card_count = db.scalar(
        select(func.count()).select_from(CatalogCard).where(
            CatalogCard.catalog_set_id == set_id
        )
    )
    payload = CatalogSetResponse.model_validate(catalog_set)
    payload.card_count = int(card_count or 0)
    return payload


def list_catalog_set_cards(
    db: Session,
    set_id: str,
    *,
    q: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> List[CatalogSetCardResponse]:
    """Search/paginate cards inside one imported set."""
    get_catalog_set(db, set_id)

    stmt = select(CatalogCard).where(CatalogCard.catalog_set_id == set_id)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(
            (CatalogCard.player_name.ilike(pattern))
            | (CatalogCard.card_number.ilike(pattern))
            | (CatalogCard.team.ilike(pattern))
        )

    stmt = (
        stmt.order_by(CatalogCard.card_number.asc(), CatalogCard.player_name.asc())
        .offset(offset)
        .limit(limit)
    )
    rows = list(db.scalars(stmt).all())
    responses: List[CatalogSetCardResponse] = []
    for row in rows:
        item = CatalogSetCardResponse.model_validate(row)
        # Present empty identity strings as null in API responses.
        item.subset = row.subset or None
        item.parallel = row.parallel or None
        item.variation = row.variation or None
        responses.append(item)
    return responses
