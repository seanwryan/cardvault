"""Deterministic matching of owned Cards to checklist CatalogCards.

Hierarchy-counting rule
-----------------------
A set-backed collection counts inventory cards that are:
  1. directly assigned to the collection, OR
  2. assigned to a descendant collection that shares the same card_set_id.

Unrelated sibling/parent cards are never counted. Nested folders of a different
CardSet are ignored.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.card import Card
from app.models.catalog import CatalogCard
from app.models.checklist_link import CardChecklistLink
from app.models.collection import Collection
from app.services.checklist_classification import identity_key, normalize_number, normalize_text

MatchMethod = str  # exact_provider | exact_identity | exact_number | conservative | unmatched | ambiguous


@dataclass
class OwnedMatch:
    card: Card
    catalog_card_id: Optional[str]
    method: MatchMethod
    ambiguous_catalog_ids: List[str] = field(default_factory=list)
    quantity: int = 1


def collection_scope_ids(db: Session, collection: Collection) -> List[str]:
    """Return collection ids whose cards count toward this set's progress."""
    ids = [collection.id]
    if not collection.card_set_id:
        return ids

    # BFS descendants that share the same CardSet.
    frontier = [collection.id]
    seen: Set[str] = {collection.id}
    while frontier:
        parent_id = frontier.pop()
        children = list(
            db.scalars(
                select(Collection).where(Collection.parent_id == parent_id)
            ).all()
        )
        for child in children:
            if child.id in seen:
                continue
            seen.add(child.id)
            if child.card_set_id == collection.card_set_id:
                ids.append(child.id)
                frontier.append(child.id)
            # Descend into children even when different set? No — stop at different set.
            elif child.card_set_id is None and child.collection_type != "set":
                # Manual nested folders under a set still belong to this binder.
                ids.append(child.id)
                frontier.append(child.id)
    return ids


def load_owned_cards(db: Session, collection_ids: List[str]) -> List[Card]:
    if not collection_ids:
        return []
    return list(
        db.scalars(select(Card).where(Card.collection_id.in_(collection_ids))).all()
    )


def load_checklist(db: Session, catalog_set_id: str) -> List[CatalogCard]:
    return list(
        db.scalars(
            select(CatalogCard).where(CatalogCard.catalog_set_id == catalog_set_id)
        ).all()
    )


def load_manual_links(
    db: Session, *, collection_id: str, card_ids: List[str]
) -> Dict[str, CardChecklistLink]:
    if not card_ids:
        return {}
    rows = list(
        db.scalars(
            select(CardChecklistLink).where(
                CardChecklistLink.collection_id == collection_id,
                CardChecklistLink.card_id.in_(card_ids),
            )
        ).all()
    )
    return {row.card_id: row for row in rows}


def match_owned_to_checklist(
    owned_cards: List[Card],
    checklist: List[CatalogCard],
    manual_links: Dict[str, CardChecklistLink],
) -> List[OwnedMatch]:
    """Match each owned card to at most one checklist entry."""
    by_provider: Dict[Tuple[str, str], List[CatalogCard]] = defaultdict(list)
    by_identity: Dict[Tuple[str, str, str], List[CatalogCard]] = defaultdict(list)
    by_number: Dict[str, List[CatalogCard]] = defaultdict(list)
    by_conservative: Dict[Tuple[str, str, str, str], List[CatalogCard]] = defaultdict(list)
    checklist_by_id = {row.id: row for row in checklist}

    for row in checklist:
        if row.source_record_id:
            by_provider[("cardsight", row.source_record_id.lower())].append(row)
            by_provider[("local", row.source_record_id.lower())].append(row)
        by_provider[("local", row.id.lower())].append(row)
        ident = identity_key(
            card_number=row.card_number,
            subset=row.subset_name or row.subset,
            parallel=row.parallel_name or row.parallel,
        )
        by_identity[ident].append(row)
        number = row.card_number_normalized or normalize_number(row.card_number)
        if number:
            by_number[number].append(row)
        by_conservative[
            (
                number,
                row.player_normalized or normalize_text(row.player_name),
                normalize_text(row.subset_name or row.subset),
                normalize_text(row.parallel_name or row.parallel),
            )
        ].append(row)

    # First owned card to claim a checklist entry wins for uniqueness later;
    # matching itself still assigns each card a method.
    claimed: Set[str] = set()
    results: List[OwnedMatch] = []

    for card in owned_cards:
        qty = max(int(card.quantity or 1), 1)
        manual = manual_links.get(card.id)
        if manual and manual.catalog_card_id in checklist_by_id:
            method = (
                "manual"
                if manual.is_manual
                else (manual.match_method or "exact_provider")
            )
            results.append(
                OwnedMatch(
                    card=card,
                    catalog_card_id=manual.catalog_card_id,
                    method=method,
                    quantity=qty,
                )
            )
            claimed.add(manual.catalog_card_id)
            continue

        # 1) Exact provider identity
        provider = (card.catalog_provider or "").strip().lower()
        provider_card_id = (card.catalog_card_id or "").strip().lower()
        if provider and provider_card_id:
            hits = by_provider.get((provider, provider_card_id), [])
            if len(hits) == 1:
                results.append(
                    OwnedMatch(
                        card=card,
                        catalog_card_id=hits[0].id,
                        method="exact_provider",
                        quantity=qty,
                    )
                )
                continue
            if len(hits) > 1:
                results.append(
                    OwnedMatch(
                        card=card,
                        catalog_card_id=None,
                        method="ambiguous",
                        ambiguous_catalog_ids=[h.id for h in hits],
                        quantity=qty,
                    )
                )
                continue

        # 2) Exact identity: number + subset + parallel
        ident = identity_key(
            card_number=card.card_number,
            subset=card.subset,
            parallel=card.parallel,
        )
        hits = by_identity.get(ident, [])
        if len(hits) == 1:
            results.append(
                OwnedMatch(
                    card=card,
                    catalog_card_id=hits[0].id,
                    method="exact_identity",
                    quantity=qty,
                )
            )
            continue
        if len(hits) > 1:
            results.append(
                OwnedMatch(
                    card=card,
                    catalog_card_id=None,
                    method="ambiguous",
                    ambiguous_catalog_ids=[h.id for h in hits],
                    quantity=qty,
                )
            )
            continue

        # 2b) Parallel variant of a base checklist row (empty checklist parallel).
        # Owning any parallel of the same number+subset still completes that entry.
        if normalize_text(card.parallel):
            base_ident = identity_key(
                card_number=card.card_number,
                subset=card.subset,
                parallel="",
            )
            base_hits = by_identity.get(base_ident, [])
            if len(base_hits) == 1:
                results.append(
                    OwnedMatch(
                        card=card,
                        catalog_card_id=base_hits[0].id,
                        method="exact_identity",
                        quantity=qty,
                    )
                )
                continue

        # 3) Unique card number within the checklist
        number = normalize_number(card.card_number)
        if number:
            hits = by_number.get(number, [])
            if len(hits) == 1:
                results.append(
                    OwnedMatch(
                        card=card,
                        catalog_card_id=hits[0].id,
                        method="exact_number",
                        quantity=qty,
                    )
                )
                continue
            if len(hits) > 1:
                # Fall through to conservative if possible; else ambiguous.
                cons = by_conservative.get(
                    (
                        number,
                        normalize_text(card.player_name),
                        normalize_text(card.subset),
                        normalize_text(card.parallel),
                    ),
                    [],
                )
                if len(cons) == 1:
                    results.append(
                        OwnedMatch(
                            card=card,
                            catalog_card_id=cons[0].id,
                            method="conservative",
                            quantity=qty,
                        )
                    )
                    continue
                # Parallel of a base checklist row when number is shared across subsets.
                if normalize_text(card.parallel):
                    cons_base = by_conservative.get(
                        (
                            number,
                            normalize_text(card.player_name),
                            normalize_text(card.subset),
                            "",
                        ),
                        [],
                    )
                    if len(cons_base) == 1:
                        results.append(
                            OwnedMatch(
                                card=card,
                                catalog_card_id=cons_base[0].id,
                                method="conservative",
                                quantity=qty,
                            )
                        )
                        continue
                results.append(
                    OwnedMatch(
                        card=card,
                        catalog_card_id=None,
                        method="ambiguous",
                        ambiguous_catalog_ids=[h.id for h in hits],
                        quantity=qty,
                    )
                )
                continue

        # 4) Conservative: number + player + subset + parallel
        cons = by_conservative.get(
            (
                number,
                normalize_text(card.player_name),
                normalize_text(card.subset),
                normalize_text(card.parallel),
            ),
            [],
        )
        if len(cons) == 1:
            results.append(
                OwnedMatch(
                    card=card,
                    catalog_card_id=cons[0].id,
                    method="conservative",
                    quantity=qty,
                )
            )
            continue
        if len(cons) > 1:
            results.append(
                OwnedMatch(
                    card=card,
                    catalog_card_id=None,
                    method="ambiguous",
                    ambiguous_catalog_ids=[h.id for h in cons],
                    quantity=qty,
                )
            )
            continue
        if normalize_text(card.parallel):
            cons_base = by_conservative.get(
                (
                    number,
                    normalize_text(card.player_name),
                    normalize_text(card.subset),
                    "",
                ),
                [],
            )
            if len(cons_base) == 1:
                results.append(
                    OwnedMatch(
                        card=card,
                        catalog_card_id=cons_base[0].id,
                        method="conservative",
                        quantity=qty,
                    )
                )
                continue

        results.append(
            OwnedMatch(
                card=card,
                catalog_card_id=None,
                method="unmatched",
                quantity=qty,
            )
        )

    return results
