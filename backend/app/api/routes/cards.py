"""Card CRUD API routes."""

from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models.card import Sport
from app.schemas.card import CardCreate, CardResponse, CardSearchResponse, CardUpdate
from app.schemas.catalog import ValuationRefreshResponse
from app.services import cards as cards_service
from app.services import integration_runs as runs
from app.services import valuation_refresh as valuation_refresh_service

router = APIRouter(prefix="/api/cards", tags=["Cards"])
settings = get_settings()


def _card_filter_kwargs(
    *,
    q: Optional[str],
    collection_id: Optional[str],
    unfiled: Optional[bool],
    sport: Optional[Sport],
    year: Optional[int],
    manufacturer: Optional[str],
    set_name: Optional[str],
    player_name: Optional[str],
    team: Optional[str],
    condition: Optional[str],
    storage_location: Optional[str],
    favorite: Optional[bool],
    for_trade: Optional[bool],
    for_sale: Optional[bool],
    wishlist: Optional[bool],
    graded: Optional[bool],
    rookie_card: Optional[bool],
) -> dict:
    return {
        "q": q,
        "collection_id": collection_id,
        "unfiled": unfiled,
        "sport": sport,
        "year": year,
        "manufacturer": manufacturer,
        "set_name": set_name,
        "player_name": player_name,
        "team": team,
        "condition": condition,
        "storage_location": storage_location,
        "favorite": favorite,
        "for_trade": for_trade,
        "for_sale": for_sale,
        "wishlist": wishlist,
        "graded": graded,
        "rookie_card": rookie_card,
    }


@router.get(
    "",
    response_model=List[CardResponse],
    summary="List cards",
    description=(
        "Legacy list endpoint returning an array of cards. "
        "Prefer GET /api/cards/search for paginated results with totals."
    ),
)
def list_cards(
    sport: Optional[Sport] = Query(default=None),
    player_name: Optional[str] = Query(default=None),
    year: Optional[int] = Query(default=None),
    team: Optional[str] = Query(default=None),
    manufacturer: Optional[str] = Query(default=None),
    rookie_card: Optional[bool] = Query(default=None),
    collection_id: Optional[str] = Query(default=None),
    unfiled: Optional[bool] = Query(default=None),
    limit: int = Query(default=settings.default_page_limit, ge=1, le=settings.max_page_limit),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> List[CardResponse]:
    """List cards with optional filters and pagination."""
    return cards_service.list_cards(
        db,
        sport=sport,
        player_name=player_name,
        year=year,
        team=team,
        manufacturer=manufacturer,
        rookie_card=rookie_card,
        collection_id=collection_id,
        unfiled=unfiled,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/search",
    response_model=CardSearchResponse,
    summary="Search cards",
    description="Paginated card search with filters, sorting, and total count.",
)
def search_cards(
    q: Optional[str] = Query(default=None),
    collection_id: Optional[str] = Query(default=None),
    unfiled: Optional[bool] = Query(default=None),
    sport: Optional[Sport] = Query(default=None),
    year: Optional[int] = Query(default=None),
    manufacturer: Optional[str] = Query(default=None),
    set_name: Optional[str] = Query(default=None),
    player_name: Optional[str] = Query(default=None),
    team: Optional[str] = Query(default=None),
    condition: Optional[str] = Query(default=None),
    storage_location: Optional[str] = Query(default=None),
    favorite: Optional[bool] = Query(default=None),
    for_trade: Optional[bool] = Query(default=None),
    for_sale: Optional[bool] = Query(default=None),
    wishlist: Optional[bool] = Query(default=None),
    graded: Optional[bool] = Query(default=None),
    rookie_card: Optional[bool] = Query(default=None),
    sort: str = Query(default="recently_added"),
    order: str = Query(default="desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> CardSearchResponse:
    items, total = cards_service.search_cards(
        db,
        sort=sort,
        order=order,
        limit=limit,
        offset=offset,
        **_card_filter_kwargs(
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
        ),
    )
    return CardSearchResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/export.csv",
    summary="Export collection CSV",
    description="Export inventory cards as UTF-8 CSV. Respects the same filters as search.",
)
def export_cards_csv(
    q: Optional[str] = Query(default=None),
    collection_id: Optional[str] = Query(default=None),
    unfiled: Optional[bool] = Query(default=None),
    sport: Optional[Sport] = Query(default=None),
    year: Optional[int] = Query(default=None),
    manufacturer: Optional[str] = Query(default=None),
    set_name: Optional[str] = Query(default=None),
    player_name: Optional[str] = Query(default=None),
    team: Optional[str] = Query(default=None),
    condition: Optional[str] = Query(default=None),
    storage_location: Optional[str] = Query(default=None),
    favorite: Optional[bool] = Query(default=None),
    for_trade: Optional[bool] = Query(default=None),
    for_sale: Optional[bool] = Query(default=None),
    wishlist: Optional[bool] = Query(default=None),
    graded: Optional[bool] = Query(default=None),
    sort: str = Query(default="recently_added"),
    order: str = Query(default="desc"),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    filters = _card_filter_kwargs(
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
        rookie_card=None,
    )
    run = runs.start_run(
        db,
        integration_name="Collection CSV Export",
        integration_type="collection_export",
        direction="outbound",
        source_system="CardVault",
        target_system="CSV",
        commit=False,
    )
    try:
        csv_text, count = cards_service.export_cards_csv(
            db,
            sort=sort,
            order=order,
            **filters,
        )
        runs.update_counts(
            db,
            run,
            received_count=count,
            created_count=count,
            commit=False,
        )
        runs.complete_run(
            db,
            run,
            metadata={"exported_count": count, "format": "csv"},
            commit=True,
        )
    except Exception as exc:  # noqa: BLE001
        runs.fail_run(db, run, error_summary=str(exc), commit=True)
        raise

    filename = f"cardvault-collection-{date.today().isoformat()}.csv"
    return StreamingResponse(
        iter([csv_text]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/{card_id}",
    response_model=CardResponse,
    summary="Get a card",
    responses={404: {"description": "Card not found"}},
)
def get_card(card_id: str, db: Session = Depends(get_db)) -> CardResponse:
    """Get one card by ID."""
    return cards_service.get_card(db, card_id)


@router.get(
    "/{card_id}/checklist-match",
    summary="Suggest a checklist match for an owned card",
    responses={404: {"description": "Card not found"}},
)
def get_card_checklist_match(card_id: str, db: Session = Depends(get_db)) -> dict:
    from app.services import checklist_link_repair

    card = cards_service.get_card(db, card_id)
    return checklist_link_repair.suggest_match_for_card(db, card)


@router.post(
    "/{card_id}/checklist-match",
    summary="Link or auto-repair a checklist match for an owned card",
    responses={404: {"description": "Card not found"}},
)
def post_card_checklist_match(
    card_id: str,
    checklist_entry_id: Optional[str] = Query(default=None),
    auto: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> dict:
    from app.services import checklist_link_repair

    card = cards_service.get_card(db, card_id)
    if checklist_entry_id:
        checklist_link_repair.link_card_to_checklist_entry(
            db,
            card=card,
            checklist_entry_id=checklist_entry_id,
            match_method="manual",
            is_manual=True,
            commit=True,
        )
        return checklist_link_repair.suggest_match_for_card(db, card)
    if auto:
        return checklist_link_repair.auto_repair_card(db, card_id)
    return checklist_link_repair.suggest_match_for_card(db, card)


@router.post(
    "",
    response_model=CardResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a card",
)
def create_card(card_in: CardCreate, db: Session = Depends(get_db)) -> CardResponse:
    """Create a new card."""
    return cards_service.create_card(db, card_in)


@router.patch(
    "/{card_id}",
    response_model=CardResponse,
    summary="Update a card",
    responses={404: {"description": "Card not found"}},
)
def update_card(
    card_id: str,
    card_in: CardUpdate,
    db: Session = Depends(get_db),
) -> CardResponse:
    """Partially update a card."""
    return cards_service.update_card(db, card_id, card_in)


@router.post(
    "/{card_id}/valuation/refresh",
    response_model=ValuationRefreshResponse,
    summary="Refresh CardSight valuation",
)
def refresh_card_valuation(
    card_id: str,
    force: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> ValuationRefreshResponse:
    """Refresh valuation for one inventory card."""
    return valuation_refresh_service.refresh_card_valuation(db, card_id, force=force)


@router.delete(
    "/{card_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a card",
    responses={404: {"description": "Card not found"}},
)
def delete_card(card_id: str, db: Session = Depends(get_db)) -> Response:
    """Delete a card by ID."""
    cards_service.delete_card(db, card_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
