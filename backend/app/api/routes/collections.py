"""Collection API routes."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models.card import Sport
from app.schemas.card import CardResponse
from app.schemas.card_set import (
    CreateCollectionFromCardSetRequest,
    ManualCardSetCreateRequest,
)
from app.schemas.collection import (
    CollectionCreate,
    CollectionResponse,
    CollectionTreeResponse,
    CollectionUpdate,
)
from app.schemas.collection_progress import (
    ChecklistLinkRequest,
    ChecklistListResponse,
    CollectionProgressResponse,
    ProgressOverviewResponse,
)
from app.schemas.fast_entry import (
    FastEntryCreateRequest,
    FastEntryCreateResponse,
    FastEntrySearchResponse,
    FastEntryUndoRequest,
    FastEntryUndoResponse,
)
from app.services import card_sets as card_sets_service
from app.services import cards as cards_service
from app.services import collection_progress as progress_service
from app.services import collections as collections_service
from app.services import fast_entry as fast_entry_service

router = APIRouter(prefix="/api/collections", tags=["Collections"])
settings = get_settings()


@router.get(
    "",
    response_model=List[CollectionResponse],
    summary="List collections",
    description="Return all collections in a flat list with direct card and child counts.",
)
def list_collections(db: Session = Depends(get_db)) -> List[CollectionResponse]:
    """List all collections flat."""
    return collections_service.list_collections(db)


@router.get(
    "/tree",
    response_model=CollectionTreeResponse,
    summary="Collection tree",
    description="Return root collections with nested children.",
)
def get_collection_tree(db: Session = Depends(get_db)) -> CollectionTreeResponse:
    """Return the nested collection tree."""
    return CollectionTreeResponse(
        collections=collections_service.get_collection_tree(db)
    )


@router.get(
    "/progress-overview",
    response_model=ProgressOverviewResponse,
    summary="Progress overview for tracked sets",
    description=(
        "Local-only aggregate of set-backed collections that have an imported "
        "checklist. Never contacts CardSight."
    ),
)
def get_progress_overview(db: Session = Depends(get_db)) -> ProgressOverviewResponse:
    return ProgressOverviewResponse.model_validate(
        progress_service.progress_overview(db)
    )


@router.get(
    "/{collection_id}",
    response_model=CollectionResponse,
    summary="Get a collection",
    responses={404: {"description": "Collection not found"}},
)
def get_collection(
    collection_id: str,
    db: Session = Depends(get_db),
) -> CollectionResponse:
    """Get one collection with summary counts."""
    return collections_service.get_collection(db, collection_id)


@router.post(
    "",
    response_model=CollectionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a collection",
    description="Create a root or nested folder. parent_id is optional.",
)
def create_collection(
    payload: CollectionCreate,
    db: Session = Depends(get_db),
) -> CollectionResponse:
    """Create a collection folder."""
    return collections_service.create_collection(db, payload)


@router.post(
    "/from-card-set",
    response_model=CollectionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create set-backed collection",
    description=(
        "Create a child collection linked to a tracked CardSet from a selected "
        "search result. Does not call CardSight."
    ),
    responses={409: {"description": "Duplicate set collection under same parent"}},
)
def create_collection_from_card_set(
    payload: CreateCollectionFromCardSetRequest,
    db: Session = Depends(get_db),
) -> CollectionResponse:
    result = card_sets_service.create_collection_from_card_set(db, payload)
    return result["collection"]


@router.post(
    "/from-manual-set",
    response_model=CollectionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create manual set-backed collection",
    description="Create a set-backed collection without CardSight using manual metadata.",
)
def create_collection_from_manual_set(
    payload: ManualCardSetCreateRequest,
    db: Session = Depends(get_db),
) -> CollectionResponse:
    result = card_sets_service.create_manual_set_collection(db, payload)
    return result["collection"]


@router.patch(
    "/{collection_id}",
    response_model=CollectionResponse,
    summary="Update a collection",
    description=(
        "Rename a collection, update its description, or move it under another "
        "collection. Circular nesting is rejected."
    ),
    responses={
        400: {"description": "Invalid parent assignment"},
        404: {"description": "Collection not found"},
    },
)
def update_collection(
    collection_id: str,
    payload: CollectionUpdate,
    db: Session = Depends(get_db),
) -> CollectionResponse:
    """Partially update a collection."""
    return collections_service.update_collection(db, collection_id, payload)


@router.delete(
    "/{collection_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a collection",
    description=(
        "Delete a collection only when it has no child collections and no cards. "
        "Does not cascade."
    ),
    responses={
        404: {"description": "Collection not found"},
        409: {"description": "Collection is not empty"},
    },
)
def delete_collection(
    collection_id: str,
    db: Session = Depends(get_db),
) -> Response:
    """Delete an empty leaf collection."""
    collections_service.delete_collection(db, collection_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{collection_id}/cards",
    response_model=List[CardResponse],
    summary="List cards in a collection",
    description=(
        "Return cards directly assigned to this collection. Supports the same "
        "search/filter/pagination parameters as GET /api/cards."
    ),
    responses={404: {"description": "Collection not found"}},
)
def list_collection_cards(
    collection_id: str,
    sport: Optional[Sport] = Query(default=None),
    player_name: Optional[str] = Query(default=None),
    year: Optional[int] = Query(default=None),
    team: Optional[str] = Query(default=None),
    manufacturer: Optional[str] = Query(default=None),
    rookie_card: Optional[bool] = Query(default=None),
    limit: int = Query(
        default=settings.default_page_limit,
        ge=1,
        le=settings.max_page_limit,
    ),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> List[CardResponse]:
    """List cards directly inside a collection."""
    collections_service.get_collection(db, collection_id)
    return cards_service.list_cards(
        db,
        sport=sport,
        player_name=player_name,
        year=year,
        team=team,
        manufacturer=manufacturer,
        rookie_card=rookie_card,
        collection_id=collection_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{collection_id}/progress",
    response_model=CollectionProgressResponse,
    summary="Set collection progress",
    description=(
        "Local-only checklist progress for a set-backed collection. "
        "Never contacts CardSight. Counts direct cards plus same-CardSet "
        "descendant folders (and manual nested folders under the set)."
    ),
)
def get_collection_progress(
    collection_id: str,
    db: Session = Depends(get_db),
) -> CollectionProgressResponse:
    return CollectionProgressResponse.model_validate(
        progress_service.compute_progress(db, collection_id)
    )


@router.get(
    "/{collection_id}/checklist",
    response_model=ChecklistListResponse,
    summary="Browse set checklist with ownership",
)
def list_collection_checklist(
    collection_id: str,
    status_filter: str = Query(default="all", alias="status"),
    group: str = Query(default="all"),
    player: str = Query(default=""),
    team: str = Query(default=""),
    card_number: str = Query(default=""),
    subset: str = Query(default=""),
    flag: str = Query(default="all"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    sort: str = Query(default="card_number"),
    db: Session = Depends(get_db),
) -> ChecklistListResponse:
    return ChecklistListResponse.model_validate(
        progress_service.list_checklist_items(
            db,
            collection_id,
            status_filter=status_filter,
            group=group,
            player=player,
            team=team,
            card_number=card_number,
            subset=subset,
            flag=flag,
            page=page,
            page_size=page_size,
            sort=sort,
        )
    )


@router.get(
    "/{collection_id}/fast-entry/search",
    response_model=FastEntrySearchResponse,
    summary="Local checklist Fast Add search (no external calls)",
)
def fast_entry_search(
    collection_id: str,
    q: str = Query(default="", max_length=255),
    limit: int = Query(default=12, ge=1, le=40),
    db: Session = Depends(get_db),
) -> FastEntrySearchResponse:
    return FastEntrySearchResponse.model_validate(
        fast_entry_service.search_fast_entry(db, collection_id, q=q, limit=limit)
    )


@router.post(
    "/{collection_id}/fast-entry",
    response_model=FastEntryCreateResponse,
    summary="Add a checklist card quickly (local-only)",
)
def fast_entry_create(
    collection_id: str,
    payload: FastEntryCreateRequest,
    db: Session = Depends(get_db),
) -> FastEntryCreateResponse:
    return FastEntryCreateResponse.model_validate(
        fast_entry_service.create_fast_entry(
            db,
            collection_id,
            checklist_entry_id=payload.checklist_entry_id,
            duplicate_behavior=payload.duplicate_behavior,
            parallel=payload.parallel,
            checklist_variant_id=payload.checklist_variant_id,
            serial_number=payload.serial_number,
            serial_total=payload.serial_total,
        )
    )


@router.post(
    "/{collection_id}/fast-entry/undo",
    response_model=FastEntryUndoResponse,
    summary="Undo the most recent Fast Add action",
)
def fast_entry_undo(
    collection_id: str,
    payload: FastEntryUndoRequest,
    db: Session = Depends(get_db),
) -> FastEntryUndoResponse:
    return FastEntryUndoResponse.model_validate(
        fast_entry_service.undo_fast_entry(
            db,
            collection_id,
            card_id=payload.card_id,
            previous_quantity=payload.previous_quantity,
        )
    )


@router.get(
    "/{collection_id}/checklist/suggest",
    summary="Suggest a checklist match from card identity fields",
)
def suggest_checklist_match(
    collection_id: str,
    card_number: str = Query(..., min_length=1),
    subset: Optional[str] = Query(default=None),
    player_name: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> dict:
    from app.services import checklist_link_repair

    return checklist_link_repair.suggest_match_for_identity(
        db,
        collection_id=collection_id,
        card_number=card_number,
        subset=subset,
        player_name=player_name,
    )


@router.post(
    "/{collection_id}/checklist/{checklist_card_id}/link",
    response_model=CollectionProgressResponse,
    summary="Manually link an owned card to a checklist entry",
)
def link_checklist_card(
    collection_id: str,
    checklist_card_id: str,
    payload: ChecklistLinkRequest,
    db: Session = Depends(get_db),
) -> CollectionProgressResponse:
    return CollectionProgressResponse.model_validate(
        progress_service.link_owned_card(
            db,
            collection_id,
            checklist_card_id,
            payload.owned_card_id,
        )
    )


@router.delete(
    "/{collection_id}/checklist/{checklist_card_id}/link/{owned_card_id}",
    response_model=CollectionProgressResponse,
    summary="Remove a manual checklist link",
)
def unlink_checklist_card(
    collection_id: str,
    checklist_card_id: str,
    owned_card_id: str,
    db: Session = Depends(get_db),
) -> CollectionProgressResponse:
    return CollectionProgressResponse.model_validate(
        progress_service.unlink_owned_card(
            db,
            collection_id,
            checklist_card_id,
            owned_card_id,
        )
    )
