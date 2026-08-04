"""Local checklist Fast Add: search and create with zero external calls."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.card import Card, Sport
from app.models.card_set import CardSet
from app.models.catalog import CatalogCard
from app.models.checklist_link import CardChecklistLink
from app.models.collection import Collection
from app.services import checklist_link_repair
from app.services import checklist_matching as matching
from app.services import collection_progress as progress_service
from app.services.provider_cache import normalize_card_number, normalize_query


def _sport_from_card_set(card_set: CardSet) -> Sport:
    raw = (card_set.sport or "").strip().lower()
    if raw in {"baseball", "mlb"}:
        return Sport.BASEBALL
    return Sport.BASKETBALL


def _year_from_card_set(card_set: CardSet) -> int:
    label = (card_set.year or "").strip()
    if not label:
        return 2025
    try:
        return int(label.split("-")[0].split("/")[0])
    except ValueError:
        return 2025


def _subset_of(row: CatalogCard) -> Optional[str]:
    return (row.subset_name or row.subset or "").strip() or None


def _parallel_of(row: CatalogCard) -> Optional[str]:
    return (row.parallel_name or row.parallel or "").strip() or None


def _serialize_row(
    row: CatalogCard,
    *,
    owned_quantity: int,
    owned_card_id: Optional[str],
    match_kind: str,
    score: int,
) -> Dict[str, Any]:
    from app.services.checklist_metadata_inference import display_labels_from_flags

    subset = _subset_of(row)
    parallel = _parallel_of(row)
    labels = display_labels_from_flags(
        rookie_card=bool(row.rookie_card),
        autograph=bool(row.autograph),
        memorabilia=bool(row.memorabilia),
        is_numbered=bool(row.is_numbered),
        serial_number_limit=row.serial_number_limit,
        print_run_text=row.print_run_text,
    )
    return {
        "checklist_entry_id": row.id,
        "card_number": row.card_number,
        "player_name": row.player_name,
        "team": row.team,
        "subset": subset,
        "parallel": parallel,
        "checklist_group": row.checklist_group,
        "insert_name": row.insert_name,
        "rookie_card": bool(row.rookie_card),
        "autograph": bool(row.autograph),
        "memorabilia": bool(row.memorabilia),
        "is_numbered": bool(row.is_numbered),
        "serial_number_limit": row.serial_number_limit,
        "print_run_text": row.print_run_text,
        "display_labels": labels,
        "source_record_id": row.source_record_id,
        "already_owned": owned_quantity > 0,
        "owned_quantity": owned_quantity,
        "owned_card_id": owned_card_id,
        "match_kind": match_kind,
        "score": score,
    }


def _ownership_index(
    db: Session,
    collection: Collection,
    checklist: List[CatalogCard],
) -> Dict[str, Tuple[int, Optional[str]]]:
    """Map checklist_entry_id -> (owned_quantity, owned_card_id)."""
    scope_ids = matching.collection_scope_ids(db, collection)
    owned_cards = matching.load_owned_cards(db, scope_ids)
    card_ids = [card.id for card in owned_cards]
    links = matching.load_manual_links(
        db, collection_id=collection.id, card_ids=card_ids
    )
    # Also load links for cards in scope even if collection_id on link differs?
    # Prefer any link for owned cards to this catalog set.
    all_links = list(
        db.scalars(
            select(CardChecklistLink).where(CardChecklistLink.card_id.in_(card_ids))
        ).all()
    ) if card_ids else []
    by_card = {link.card_id: link for link in all_links}
    by_card.update(links)

    matches = matching.match_owned_to_checklist(owned_cards, checklist, by_card)
    owned: Dict[str, Tuple[int, Optional[str]]] = {}
    for match in matches:
        if not match.catalog_card_id:
            continue
        qty = max(int(match.quantity or 1), 1)
        prev = owned.get(match.catalog_card_id)
        if prev:
            owned[match.catalog_card_id] = (prev[0] + qty, prev[1] or match.card.id)
        else:
            owned[match.catalog_card_id] = (qty, match.card.id)
    return owned


def search_fast_entry(
    db: Session,
    collection_id: str,
    *,
    q: str,
    limit: int = 12,
) -> Dict[str, Any]:
    collection, card_set = progress_service.resolve_set_collection(db, collection_id)
    if collection.collection_type != "set" or card_set is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Fast Add is only available for set-backed collections",
        )

    raw = (q or "").strip()
    normalized = normalize_query(raw)
    number_norm = normalize_card_number(raw)

    if not card_set.catalog_set_id:
        return {
            "collection_id": collection.id,
            "checklist_imported": False,
            "query": raw,
            "normalized_query": normalized,
            "exact_match": False,
            "ambiguous": False,
            "results": [],
            "message": "Import a checklist to use Fast Add.",
        }

    if not raw:
        return {
            "collection_id": collection.id,
            "checklist_imported": True,
            "query": raw,
            "normalized_query": normalized,
            "exact_match": False,
            "ambiguous": False,
            "results": [],
            "message": None,
        }

    checklist = matching.load_checklist(db, card_set.catalog_set_id)
    progress_service.ensure_classifications(db, checklist)
    owned = _ownership_index(db, collection, checklist)

    scored: List[Tuple[int, str, CatalogCard]] = []
    for row in checklist:
        row_number = row.card_number_normalized or normalize_card_number(row.card_number)
        row_player = row.player_normalized or normalize_query(row.player_name)
        row_team = row.team_normalized or normalize_query(row.team or "")
        row_subset = normalize_query(_subset_of(row) or "")
        if number_norm and row_number == number_norm:
            scored.append((1000, "exact_number", row))
        elif number_norm and row_number.startswith(number_norm) and len(number_norm) >= 1:
            scored.append((500 + min(len(number_norm), 40), "number_prefix", row))
        elif normalized and row_player == normalized:
            scored.append((300, "exact_player", row))
        elif normalized and len(normalized) >= 2 and normalized in row_player:
            scored.append((100, "player_contains", row))
        elif normalized and len(normalized) >= 2 and row_subset and normalized in row_subset:
            scored.append((80, "subset_contains", row))
        elif normalized and len(normalized) >= 2 and row_team and normalized in row_team:
            scored.append((60, "team_contains", row))

    scored.sort(
        key=lambda item: (
            -item[0],
            item[2].card_number.lower(),
            item[2].player_name.lower(),
            (_subset_of(item[2]) or "").lower(),
        )
    )

    exact_rows = [row for score, kind, row in scored if kind == "exact_number"]
    exact_match = len(exact_rows) == 1
    ambiguous = len(exact_rows) > 1

    # Prefer showing exact-number hits first when present.
    if exact_rows:
        selected = exact_rows if ambiguous else exact_rows[:1]
        # Still include a few additional suggestions after exact/ambiguous list.
        extras = [
            (score, kind, row)
            for score, kind, row in scored
            if row not in exact_rows
        ][: max(0, limit - len(selected))]
        ordered = [(1000, "exact_number", row) for row in selected] + extras
    else:
        ordered = scored[:limit]

    results = []
    for score, kind, row in ordered[:limit]:
        qty, owned_id = owned.get(row.id, (0, None))
        results.append(
            _serialize_row(
                row,
                owned_quantity=qty,
                owned_card_id=owned_id,
                match_kind=kind,
                score=score,
            )
        )

    return {
        "collection_id": collection.id,
        "checklist_imported": True,
        "query": raw,
        "normalized_query": normalized or number_norm,
        "exact_match": exact_match,
        "ambiguous": ambiguous,
        "results": results,
        "message": None if results else "No checklist matches.",
    }


def create_fast_entry(
    db: Session,
    collection_id: str,
    *,
    checklist_entry_id: str,
    duplicate_behavior: str = "increment_quantity",
    parallel: Optional[str] = None,
    checklist_variant_id: Optional[str] = None,
    serial_number: Optional[int] = None,
    serial_total: Optional[int] = None,
) -> Dict[str, Any]:
    collection, card_set = progress_service.resolve_set_collection(db, collection_id)
    if collection.collection_type != "set" or card_set is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Fast Add is only available for set-backed collections",
        )
    if not card_set.catalog_set_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Import a checklist to use Fast Add.",
        )

    entry = db.get(CatalogCard, checklist_entry_id)
    if entry is None or entry.catalog_set_id != card_set.catalog_set_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Checklist entry does not belong to this collection's set",
        )

    from app.services import checklist_variants as variants_service

    resolved_variant = variants_service.resolve_variant_for_entry(
        db,
        entry.id,
        parallel_name=parallel,
        checklist_variant_id=checklist_variant_id,
    )
    if resolved_variant is not None and parallel is None and checklist_variant_id:
        parallel = (
            None
            if resolved_variant.is_standard
            else resolved_variant.name
        )
    if resolved_variant is not None and serial_total is None and resolved_variant.serial_limit:
        serial_total = resolved_variant.serial_limit

    checklist = matching.load_checklist(db, card_set.catalog_set_id)
    owned = _ownership_index(db, collection, checklist)
    owned_qty, owned_card_id = owned.get(entry.id, (0, None))

    subset = _subset_of(entry)
    checklist_parallel = _parallel_of(entry)
    # Explicit parallel override (including empty string for Standard).
    if parallel is not None:
        resolved_parallel = (parallel or "").strip() or None
    elif resolved_variant is not None and not resolved_variant.is_standard:
        resolved_parallel = resolved_variant.name
    else:
        resolved_parallel = checklist_parallel
    confirmation_base = f"#{entry.card_number} · {entry.player_name}"

    # Quantity increment only when no parallel/serial override is requested.
    can_increment = (
        parallel is None
        and checklist_variant_id is None
        and serial_number is None
        and serial_total is None
    )
    if (
        can_increment
        and owned_qty > 0
        and owned_card_id
        and duplicate_behavior == "increment_quantity"
    ):
        card = db.get(Card, owned_card_id)
        if card is None:
            raise HTTPException(status_code=404, detail="Owned card not found")
        card.quantity = max(int(card.quantity or 1), 1) + 1
        if subset and not (card.subset or "").strip():
            card.subset = subset
        db.add(card)
        # Ensure link exists.
        checklist_link_repair.link_card_to_checklist_entry(
            db,
            card=card,
            checklist_entry_id=entry.id,
            match_method="fast_entry",
            is_manual=False,
            commit=False,
        )
        db.commit()
        db.refresh(card)
        progress = progress_service.compute_progress(db, collection_id)
        return {
            "action": "quantity_incremented",
            "card_id": card.id,
            "checklist_entry_id": entry.id,
            "card_number": entry.card_number,
            "player_name": entry.player_name,
            "subset": subset,
            "team": entry.team,
            "quantity": card.quantity,
            "confirmation": f"Added {confirmation_base}",
            "progress": progress,
            "unique_owned_count": progress["unique_owned_count"],
            "total_owned_copies": progress["total_owned_copies"],
            "missing_count": progress["missing_count"],
        }

    sport = _sport_from_card_set(card_set)
    year = _year_from_card_set(card_set)
    manufacturer = (card_set.manufacturer or card_set.brand or "Unknown").strip()
    set_name = (
        card_set.release_name
        or card_set.display_name
        or card_set.set_name
        or collection.name
    )

    card = Card(
        sport=sport,
        player_name=entry.player_name,
        year=year,
        manufacturer=manufacturer,
        set_name=set_name,
        card_number=entry.card_number,
        team=entry.team,
        subset=subset,
        parallel=resolved_parallel,
        checklist_variant_id=resolved_variant.id if resolved_variant else None,
        serial_number=serial_number,
        serial_total=serial_total,
        rookie_card=bool(entry.rookie_card),
        autograph=bool(entry.autograph),
        memorabilia=bool(entry.memorabilia),
        quantity=1,
        collection_id=collection.id,
        catalog_provider=card_set.provider or "local",
        catalog_card_id=entry.source_record_id or entry.id,
        valuation_is_manual=True,
    )
    db.add(card)
    try:
        db.flush()
        checklist_link_repair.link_card_to_checklist_entry(
            db,
            card=card,
            checklist_entry_id=entry.id,
            match_method="fast_entry",
            is_manual=False,
            commit=False,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(card)
    progress = progress_service.compute_progress(db, collection_id)
    return {
        "action": "created",
        "card_id": card.id,
        "checklist_entry_id": entry.id,
        "card_number": entry.card_number,
        "player_name": entry.player_name,
        "subset": subset,
        "team": entry.team,
        "quantity": card.quantity,
        "confirmation": f"Added {confirmation_base}",
        "progress": progress,
        "unique_owned_count": progress["unique_owned_count"],
        "total_owned_copies": progress["total_owned_copies"],
        "missing_count": progress["missing_count"],
    }


def undo_fast_entry(
    db: Session,
    collection_id: str,
    *,
    card_id: str,
    previous_quantity: Optional[int] = None,
) -> Dict[str, Any]:
    collection, card_set = progress_service.resolve_set_collection(db, collection_id)
    if collection.collection_type != "set" or card_set is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Fast Add is only available for set-backed collections",
        )
    card = db.get(Card, card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Card not found")
    scope = set(matching.collection_scope_ids(db, collection))
    if card.collection_id not in scope:
        raise HTTPException(
            status_code=400,
            detail="Card is outside this collection scope",
        )

    if previous_quantity is not None and previous_quantity >= 1 and card.quantity > previous_quantity:
        # Undo a quantity increment by restoring previous quantity.
        card.quantity = previous_quantity
        db.add(card)
        db.commit()
        progress = progress_service.compute_progress(db, collection_id)
        return {
            "action": "quantity_decremented",
            "card_id": card.id,
            "quantity": card.quantity,
            "progress": progress,
            "unique_owned_count": progress["unique_owned_count"],
            "total_owned_copies": progress["total_owned_copies"],
            "missing_count": progress["missing_count"],
        }

    if card.quantity > 1:
        card.quantity = max(int(card.quantity) - 1, 1)
        db.add(card)
        db.commit()
        progress = progress_service.compute_progress(db, collection_id)
        return {
            "action": "quantity_decremented",
            "card_id": card.id,
            "quantity": card.quantity,
            "progress": progress,
            "unique_owned_count": progress["unique_owned_count"],
            "total_owned_copies": progress["total_owned_copies"],
            "missing_count": progress["missing_count"],
        }

    db.delete(card)
    db.commit()
    progress = progress_service.compute_progress(db, collection_id)
    return {
        "action": "deleted",
        "card_id": None,
        "quantity": None,
        "progress": progress,
        "unique_owned_count": progress["unique_owned_count"],
        "total_owned_copies": progress["total_owned_copies"],
        "missing_count": progress["missing_count"],
    }
