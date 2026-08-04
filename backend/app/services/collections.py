"""Collection service — database operations for folder hierarchy."""

from typing import Dict, List, Optional, Set

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.card import Card
from app.models.collection import Collection
from app.schemas.collection import (
    CardSetSummary,
    CollectionCreate,
    CollectionResponse,
    CollectionTreeNode,
    CollectionUpdate,
)


def _card_set_summary(collection: Collection) -> Optional[CardSetSummary]:
    card_set = getattr(collection, "card_set", None)
    if card_set is None:
        return None
    return CardSetSummary.model_validate(card_set)


def _to_response(
    collection: Collection,
    card_counts: Dict[str, int],
    child_counts: Dict[str, int],
) -> CollectionResponse:
    return CollectionResponse(
        id=collection.id,
        name=collection.name,
        description=collection.description,
        parent_id=collection.parent_id,
        card_set_id=collection.card_set_id,
        collection_type=collection.collection_type or "manual",
        card_set=_card_set_summary(collection),
        direct_card_count=card_counts.get(collection.id, 0),
        child_count=child_counts.get(collection.id, 0),
        created_at=collection.created_at,
        updated_at=collection.updated_at,
    )


def _ensure_collection_exists(db: Session, collection_id: str) -> Collection:
    """Return a collection or raise 404."""
    collection = db.get(Collection, collection_id)
    if collection is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection with id '{collection_id}' not found",
        )
    return collection


def ensure_collection_id(db: Session, collection_id: Optional[str]) -> None:
    """Validate an optional collection_id exists when provided."""
    if collection_id is None:
        return
    _ensure_collection_exists(db, collection_id)


def _child_ids(db: Session, collection_id: str) -> List[str]:
    rows = db.scalars(
        select(Collection.id).where(Collection.parent_id == collection_id)
    ).all()
    return list(rows)


def _descendant_ids(db: Session, collection_id: str) -> Set[str]:
    """Return all descendant collection IDs (not including itself)."""
    found: Set[str] = set()
    frontier = _child_ids(db, collection_id)
    while frontier:
        current = frontier.pop()
        if current in found:
            continue
        found.add(current)
        frontier.extend(_child_ids(db, current))
    return found


def _validate_parent_assignment(
    db: Session,
    *,
    collection_id: Optional[str],
    parent_id: Optional[str],
) -> None:
    """Reject self-parenting and circular nesting."""
    if parent_id is None:
        return

    if collection_id is not None and parent_id == collection_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A collection cannot be its own parent",
        )

    _ensure_collection_exists(db, parent_id)

    if collection_id is not None:
        descendants = _descendant_ids(db, collection_id)
        if parent_id in descendants:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Cannot move a collection under one of its descendants "
                    "(circular nesting is not allowed)"
                ),
            )


def _counts_maps(
    db: Session,
) -> tuple[Dict[str, int], Dict[str, int]]:
    """Return (direct_card_counts, child_counts) keyed by collection id."""
    card_rows = db.execute(
        select(Card.collection_id, func.count())
        .where(Card.collection_id.is_not(None))
        .group_by(Card.collection_id)
    ).all()
    card_counts = {row[0]: int(row[1]) for row in card_rows}

    child_rows = db.execute(
        select(Collection.parent_id, func.count())
        .where(Collection.parent_id.is_not(None))
        .group_by(Collection.parent_id)
    ).all()
    child_counts = {row[0]: int(row[1]) for row in child_rows}

    return card_counts, child_counts


def list_collections(db: Session) -> List[CollectionResponse]:
    """Return all collections flat with summary counts."""
    from sqlalchemy.orm import joinedload

    collections = list(
        db.scalars(
            select(Collection)
            .options(joinedload(Collection.card_set))
            .order_by(Collection.name.asc())
        ).unique().all()
    )
    card_counts, child_counts = _counts_maps(db)
    return [_to_response(item, card_counts, child_counts) for item in collections]


def get_collection(db: Session, collection_id: str) -> CollectionResponse:
    """Return one collection with summary counts."""
    from sqlalchemy.orm import joinedload

    collection = db.scalars(
        select(Collection)
        .options(joinedload(Collection.card_set))
        .where(Collection.id == collection_id)
    ).first()
    if collection is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection with id '{collection_id}' not found",
        )
    card_counts, child_counts = _counts_maps(db)
    return _to_response(collection, card_counts, child_counts)


def get_collection_tree(db: Session) -> List[CollectionTreeNode]:
    """Return root collections with nested children."""
    from sqlalchemy.orm import joinedload

    collections = list(
        db.scalars(select(Collection).options(joinedload(Collection.card_set))).unique().all()
    )
    card_counts, child_counts = _counts_maps(db)

    nodes: Dict[str, CollectionTreeNode] = {
        item.id: CollectionTreeNode(
            id=item.id,
            name=item.name,
            description=item.description,
            parent_id=item.parent_id,
            card_set_id=item.card_set_id,
            collection_type=item.collection_type or "manual",
            card_set=_card_set_summary(item),
            direct_card_count=card_counts.get(item.id, 0),
            child_count=child_counts.get(item.id, 0),
            created_at=item.created_at,
            updated_at=item.updated_at,
            children=[],
        )
        for item in collections
    }

    roots: List[CollectionTreeNode] = []
    for item in collections:
        node = nodes[item.id]
        if item.parent_id and item.parent_id in nodes:
            nodes[item.parent_id].children.append(node)
        else:
            roots.append(node)

    def sort_tree(nodes_list: List[CollectionTreeNode]) -> None:
        nodes_list.sort(key=lambda n: n.name.lower())
        for child in nodes_list:
            sort_tree(child.children)

    sort_tree(roots)
    return roots


def create_collection(db: Session, payload: CollectionCreate) -> CollectionResponse:
    """Create a root or nested collection."""
    _validate_parent_assignment(
        db,
        collection_id=None,
        parent_id=payload.parent_id,
    )
    collection = Collection(
        name=payload.name,
        description=payload.description,
        parent_id=payload.parent_id,
        collection_type="manual",
    )
    db.add(collection)
    db.commit()
    db.refresh(collection)
    return get_collection(db, collection.id)


def update_collection(
    db: Session,
    collection_id: str,
    payload: CollectionUpdate,
) -> CollectionResponse:
    """Rename, re-describe, or move a collection."""
    collection = _ensure_collection_exists(db, collection_id)
    updates = payload.model_dump(exclude_unset=True)

    if "parent_id" in updates:
        _validate_parent_assignment(
            db,
            collection_id=collection_id,
            parent_id=updates["parent_id"],
        )

    for field, value in updates.items():
        setattr(collection, field, value)

    db.add(collection)
    db.commit()
    db.refresh(collection)
    return get_collection(db, collection.id)


def delete_collection(db: Session, collection_id: str) -> None:
    """Delete an empty leaf collection only.

    Refuses when the collection has child folders or directly assigned cards.
    Does not cascade.
    """
    collection = _ensure_collection_exists(db, collection_id)
    card_counts, child_counts = _counts_maps(db)

    direct_cards = card_counts.get(collection_id, 0)
    children = child_counts.get(collection_id, 0)

    if children > 0 or direct_cards > 0:
        reasons: List[str] = []
        if children > 0:
            reasons.append(
                f"{children} child collection{'s' if children != 1 else ''}"
            )
        if direct_cards > 0:
            reasons.append(
                f"{direct_cards} card{'s' if direct_cards != 1 else ''}"
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot delete collection '{collection.name}' because it still has "
                + " and ".join(reasons)
                + ". Move or delete those items first."
            ),
        )

    db.delete(collection)
    db.commit()


def get_collection_breadcrumb(
    db: Session,
    collection_id: str,
) -> List[Collection]:
    """Return ancestors from root to the given collection (inclusive)."""
    collection = _ensure_collection_exists(db, collection_id)
    chain: List[Collection] = []
    current: Optional[Collection] = collection
    seen: Set[str] = set()
    while current is not None:
        if current.id in seen:
            break
        seen.add(current.id)
        chain.append(current)
        if current.parent_id is None:
            break
        current = db.get(Collection, current.parent_id)
    chain.reverse()
    return chain
