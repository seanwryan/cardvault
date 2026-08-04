"""Collection progress aggregation over an imported checklist (local-only)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional, Set

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.card_set import CardSet
from app.models.catalog import CatalogCard
from app.models.checklist_link import CardChecklistLink
from app.models.collection import Collection
from app.services import checklist_classification as classify
from app.services import checklist_matching as matching
from app.services.checklist_metadata_inference import display_labels_from_flags


GROUPS = ("base", "insert", "parallel", "other")
CATEGORY_LABELS = {
    "base": "Base Set",
    "insert": "Inserts",
    "autograph": "Autographs",
    "other": "Other",
}


def _pct(owned: int, total: int) -> Optional[float]:
    if total <= 0:
        return None
    value = round((owned / total) * 100, 1)
    return max(0.0, min(100.0, value))


def _group_bucket() -> Dict[str, int]:
    return {"owned": 0, "total": 0, "missing": 0}


def _subset_label(row: CatalogCard) -> str:
    return (row.subset_name or row.subset or "").strip() or "Base"


def _compute_variant_progress(
    db: Session,
    *,
    card_set_id: str,
    checklist: List[CatalogCard],
    owned_by_checklist: Dict[str, List[matching.OwnedMatch]],
    matches: List[matching.OwnedMatch],
) -> List[Dict[str, Any]]:
    """Progress measured by checklist group × variant.

    Denominator = number of checklist entries in the group (not serial limit).
    An owned copy counts only toward its exact checklist_variant_id (or Standard
    when parallel text is empty / is_standard). Duplicate physical copies of the
    same entry+variant count once.
    """
    from app.models.card import Card
    from app.models.checklist_group import ChecklistGroup
    from app.models.checklist_variant import ChecklistVariant

    groups = list(
        db.scalars(
            select(ChecklistGroup)
            .where(ChecklistGroup.card_set_id == card_set_id)
            .order_by(ChecklistGroup.sort_order.asc(), ChecklistGroup.name.asc())
        ).all()
    )
    if not groups:
        return []

    variants_by_group: Dict[str, List[ChecklistVariant]] = defaultdict(list)
    for variant in db.scalars(
        select(ChecklistVariant)
        .where(ChecklistVariant.card_set_id == card_set_id)
        .order_by(ChecklistVariant.sort_order.asc(), ChecklistVariant.name.asc())
    ).all():
        variants_by_group[variant.checklist_group_id].append(variant)

    entries_by_group: Dict[str, List[CatalogCard]] = defaultdict(list)
    for row in checklist:
        if row.checklist_group_id:
            entries_by_group[row.checklist_group_id].append(row)
        else:
            # Fall back: match by subset label name
            label = _subset_label(row)
            for g in groups:
                if g.name == label:
                    entries_by_group[g.id].append(row)
                    break

    # Map owned card → variant id
    owned_card_ids = [m.card.id for m in matches if m.catalog_card_id]
    cards_by_id: Dict[str, Card] = {}
    if owned_card_ids:
        for card in db.scalars(select(Card).where(Card.id.in_(owned_card_ids))).all():
            cards_by_id[card.id] = card

    # entry_id → set of variant ids owned
    owned_variants: Dict[str, Set[str]] = defaultdict(set)
    standard_by_group: Dict[str, str] = {}
    for gid, vs in variants_by_group.items():
        for v in vs:
            if v.is_standard or v.name == "Standard":
                standard_by_group[gid] = v.id
                break

    for entry_id, entry_matches in owned_by_checklist.items():
        for m in entry_matches:
            card = cards_by_id.get(m.card.id) or m.card
            if card is None:
                continue
            vid = getattr(card, "checklist_variant_id", None)
            if not vid:
                # Infer from parallel text / Standard
                entry = next((r for r in checklist if r.id == entry_id), None)
                gid = entry.checklist_group_id if entry else None
                if not gid and entry:
                    label = _subset_label(entry)
                    for g in groups:
                        if g.name == label:
                            gid = g.id
                            break
                parallel = (card.parallel or "").strip()
                if not parallel and gid:
                    vid = standard_by_group.get(gid)
                elif parallel and gid:
                    for v in variants_by_group.get(gid, []):
                        if v.name.casefold() == parallel.casefold():
                            vid = v.id
                            break
            if vid:
                owned_variants[entry_id].add(vid)

    result: List[Dict[str, Any]] = []
    for group in groups:
        entries = entries_by_group.get(group.id, [])
        total_entries = len(entries)
        variant_rows = []
        for variant in variants_by_group.get(group.id, []):
            owned_entry_ids = {
                eid
                for eid, vids in owned_variants.items()
                if variant.id in vids and any(e.id == eid for e in entries)
            }
            owned_count = len(owned_entry_ids)
            label = variant.name
            if variant.one_of_one or variant.serial_limit == 1:
                display = f"{label} 1/1"
            elif variant.serial_limit is not None:
                display = f"{label} /{variant.serial_limit}"
            else:
                display = label
            variant_rows.append(
                {
                    "id": variant.id,
                    "name": variant.name,
                    "display_name": display,
                    "variant_type": variant.variant_type,
                    "is_standard": bool(variant.is_standard),
                    "serial_limit": variant.serial_limit,
                    "one_of_one": bool(variant.one_of_one),
                    "owned": owned_count,
                    "total": total_entries,
                    "missing": max(total_entries - owned_count, 0),
                    "percentage": _pct(owned_count, total_entries),
                    "active": owned_count > 0,
                }
            )
        standard_owned = next(
            (v["owned"] for v in variant_rows if v["is_standard"]),
            0,
        )
        category = group.category or "other"
        if category == "parallel":
            category = "other"
        result.append(
            {
                "id": group.id,
                "name": group.name,
                "category": category,
                "category_label": CATEGORY_LABELS.get(category, "Other"),
                "has_standard": bool(group.has_standard),
                "entry_total": total_entries,
                "standard_owned": standard_owned,
                "active_variant_count": sum(1 for v in variant_rows if v["active"] and not v["is_standard"]),
                "variant_count": len(variant_rows),
                "variants": variant_rows,
            }
        )
    return result


def ensure_classifications(db: Session, checklist: List[CatalogCard]) -> None:
    dirty = False
    for row in checklist:
        if not row.checklist_group or not row.card_number_normalized:
            classify.apply_classification(row)
            dirty = True
    if dirty:
        db.commit()


def resolve_set_collection(db: Session, collection_id: str) -> tuple[Collection, Optional[CardSet]]:
    orm = db.get(Collection, collection_id)
    if orm is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection not found")
    card_set = None
    if orm.card_set_id:
        card_set = db.get(CardSet, orm.card_set_id)
    return orm, card_set


def compute_progress(db: Session, collection_id: str) -> Dict[str, Any]:
    collection, card_set = resolve_set_collection(db, collection_id)
    if collection.collection_type != "set" or card_set is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Progress is only available for set-backed collections",
        )

    checklist_imported = bool(card_set.catalog_set_id)
    scope_ids = matching.collection_scope_ids(db, collection)
    owned_cards = matching.load_owned_cards(db, scope_ids)
    total_owned_copies = sum(max(int(c.quantity or 1), 1) for c in owned_cards)

    base_payload: Dict[str, Any] = {
        "collection_id": collection.id,
        "card_set_id": card_set.id,
        "checklist_imported": checklist_imported,
        "checklist_card_count": 0,
        "unique_owned_count": 0,
        "total_owned_copies": total_owned_copies,
        "missing_count": 0,
        "duplicate_copy_count": 0,
        "unmatched_owned_count": 0,
        "ambiguous_owned_count": 0,
        "completion_percentage": None,
        "groups": {
            name: {**_group_bucket(), "percentage": None} for name in GROUPS
        },
        "full_release": {**_group_bucket(), "percentage": None},
        "subsets": [],
        "variant_groups": [],
        "collection_stats_only": not checklist_imported,
    }

    if not checklist_imported:
        # Local identity duplicates without a checklist.
        identity_counts: Dict[tuple, int] = defaultdict(int)
        for card in owned_cards:
            key = (
                classify.normalize_number(card.card_number),
                classify.normalize_text(card.player_name),
                classify.normalize_text(card.subset),
                classify.normalize_text(card.parallel),
            )
            identity_counts[key] += max(int(card.quantity or 1), 1)
        unique = len(identity_counts)
        duplicates = sum(max(qty - 1, 0) for qty in identity_counts.values())
        base_payload["unique_owned_count"] = unique
        base_payload["duplicate_copy_count"] = duplicates
        return base_payload

    checklist = matching.load_checklist(db, card_set.catalog_set_id)
    ensure_classifications(db, checklist)
    manual = matching.load_manual_links(
        db, collection_id=collection.id, card_ids=[c.id for c in owned_cards]
    )
    matches = matching.match_owned_to_checklist(owned_cards, checklist, manual)

    owned_by_checklist: Dict[str, List[matching.OwnedMatch]] = defaultdict(list)
    unmatched = 0
    ambiguous = 0
    for match in matches:
        if match.method == "unmatched":
            unmatched += 1
            continue
        if match.method == "ambiguous" or not match.catalog_card_id:
            ambiguous += 1
            continue
        owned_by_checklist[match.catalog_card_id].append(match)

    unique_owned = len(owned_by_checklist)
    duplicate_copies = 0
    for entry_matches in owned_by_checklist.values():
        qty = sum(m.quantity for m in entry_matches)
        duplicate_copies += max(qty - 1, 0)

    groups = {name: _group_bucket() for name in GROUPS}
    subset_totals: Dict[str, int] = defaultdict(int)
    subset_owned: Dict[str, int] = defaultdict(int)
    subset_group: Dict[str, str] = {}
    subset_order: Dict[str, int] = {}

    # Prefer source_row order when present; otherwise preserve checklist load order.
    has_source_rows = any(row.source_row is not None for row in checklist)
    if has_source_rows:
        ordered_checklist = sorted(
            checklist,
            key=lambda row: (
                row.source_row if row.source_row is not None else 10**9,
                row.card_number or "",
                row.id,
            ),
        )
    else:
        ordered_checklist = checklist

    for row in ordered_checklist:
        group = row.checklist_group or "other"
        if group not in groups:
            group = "other"
        groups[group]["total"] += 1
        if row.id in owned_by_checklist:
            groups[group]["owned"] += 1
        subset_label = (row.subset_name or row.subset or "").strip() or "Base"
        if subset_label not in subset_order:
            subset_order[subset_label] = len(subset_order)
            subset_group[subset_label] = group
        subset_totals[subset_label] += 1
        if row.id in owned_by_checklist:
            subset_owned[subset_label] += 1

    for group in groups.values():
        group["missing"] = max(group["total"] - group["owned"], 0)

    total = len(checklist)
    missing = max(total - unique_owned, 0)
    full = {
        "owned": unique_owned,
        "total": total,
        "missing": missing,
        "percentage": _pct(unique_owned, total),
    }

    # All subsets — no artificial limit. Stable checklist/source order.
    subsets = []
    for name in sorted(subset_order.keys(), key=lambda n: subset_order[n]):
        subset_total = subset_totals[name]
        owned = subset_owned.get(name, 0)
        subsets.append(
            {
                "name": name,
                "checklist_group": subset_group.get(name),
                "sort_order": subset_order[name],
                "owned": owned,
                "total": subset_total,
                "missing": max(subset_total - owned, 0),
                "percentage": _pct(owned, subset_total),
            }
        )

    variant_progress = _compute_variant_progress(
        db,
        card_set_id=card_set.id,
        checklist=ordered_checklist,
        owned_by_checklist=owned_by_checklist,
        matches=matches,
    )

    return {
        "collection_id": collection.id,
        "card_set_id": card_set.id,
        "checklist_imported": True,
        "checklist_card_count": total,
        "unique_owned_count": unique_owned,
        "total_owned_copies": total_owned_copies,
        "missing_count": missing,
        "duplicate_copy_count": duplicate_copies,
        "unmatched_owned_count": unmatched,
        "ambiguous_owned_count": ambiguous,
        "completion_percentage": _pct(unique_owned, total),
        "groups": {
            name: {
                **groups[name],
                "percentage": _pct(groups[name]["owned"], groups[name]["total"]),
            }
            for name in GROUPS
        },
        "full_release": full,
        "subsets": subsets,
        "variant_groups": variant_progress,
        "collection_stats_only": False,
    }


def list_checklist_items(
    db: Session,
    collection_id: str,
    *,
    status_filter: str = "all",
    group: str = "all",
    player: str = "",
    team: str = "",
    card_number: str = "",
    subset: str = "",
    flag: str = "all",
    page: int = 1,
    page_size: int = 50,
    sort: str = "card_number",
) -> Dict[str, Any]:
    collection, card_set = resolve_set_collection(db, collection_id)
    if collection.collection_type != "set" or card_set is None or not card_set.catalog_set_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Checklist browsing requires an imported checklist",
        )

    checklist = matching.load_checklist(db, card_set.catalog_set_id)
    ensure_classifications(db, checklist)
    scope_ids = matching.collection_scope_ids(db, collection)
    owned_cards = matching.load_owned_cards(db, scope_ids)
    manual = matching.load_manual_links(
        db, collection_id=collection.id, card_ids=[c.id for c in owned_cards]
    )
    matches = matching.match_owned_to_checklist(owned_cards, checklist, manual)

    owned_by_checklist: Dict[str, List[matching.OwnedMatch]] = defaultdict(list)
    unmatched_cards = []
    ambiguous_catalog_ids: Set[str] = set()
    for match in matches:
        if match.catalog_card_id and match.method not in {"unmatched", "ambiguous"}:
            owned_by_checklist[match.catalog_card_id].append(match)
        elif match.method == "unmatched":
            unmatched_cards.append(match)
        elif match.method == "ambiguous":
            ambiguous_catalog_ids.update(match.ambiguous_catalog_ids)

    items: List[Dict[str, Any]] = []
    for row in checklist:
        entry_matches = owned_by_checklist.get(row.id, [])
        qty = sum(m.quantity for m in entry_matches)
        owned = qty > 0
        methods = {m.method for m in entry_matches}
        method = next(iter(methods), None)
        item = {
            "id": row.id,
            "card_number": row.card_number,
            "player_name": row.player_name,
            "team": row.team,
            "subset": row.subset_name or row.subset or None,
            "parallel": row.parallel_name or row.parallel or None,
            "group": row.checklist_group or "other",
            "image_url": None,
            "owned": owned,
            "owned_quantity": qty,
            "owned_card_ids": [m.card.id for m in entry_matches],
            "match_method": method,
            "ambiguous": row.id in ambiguous_catalog_ids,
            "source_record_id": row.source_record_id,
            "rookie_card": bool(row.rookie_card),
            "autograph": bool(row.autograph),
            "memorabilia": bool(row.memorabilia),
            "is_numbered": bool(row.is_numbered),
            "serial_number_limit": row.serial_number_limit,
            "print_run_text": row.print_run_text,
            "insert_name": row.insert_name,
            "display_labels": display_labels_from_flags(
                rookie_card=bool(row.rookie_card),
                autograph=bool(row.autograph),
                memorabilia=bool(row.memorabilia),
                is_numbered=bool(row.is_numbered),
                serial_number_limit=row.serial_number_limit,
                print_run_text=row.print_run_text,
            ),
        }

        if group != "all" and item["group"] != group:
            continue
        player_q = classify.normalize_text(player)
        if player_q:
            hay = row.player_normalized or classify.normalize_text(row.player_name)
            if player_q not in hay:
                continue
        team_q = classify.normalize_text(team)
        if team_q:
            hay = row.team_normalized or classify.normalize_text(row.team)
            if team_q not in hay:
                continue
        if card_number and classify.normalize_number(card_number) != (
            row.card_number_normalized or classify.normalize_number(row.card_number)
        ):
            continue
        if subset and classify.normalize_text(subset) not in classify.normalize_text(
            item["subset"]
        ):
            continue
        if flag == "rookie" and not row.rookie_card:
            continue
        if flag == "autograph" and not row.autograph:
            continue
        if flag == "memorabilia" and not row.memorabilia:
            continue
        if flag == "numbered" and not row.is_numbered:
            continue
        if flag == "parallel" and not (row.parallel_name or row.parallel):
            continue
        if flag == "base" and item["group"] != "base":
            continue
        if flag == "insert" and item["group"] != "insert":
            continue

        if status_filter == "owned" and not owned:
            continue
        if status_filter == "missing" and owned:
            continue
        if status_filter == "duplicates" and qty <= 1:
            continue
        if status_filter == "unmatched":
            continue

        items.append(item)

    if status_filter == "unmatched":
        items = [
            {
                "id": None,
                "card_number": m.card.card_number,
                "player_name": m.card.player_name,
                "team": m.card.team,
                "subset": m.card.subset,
                "parallel": m.card.parallel,
                "group": "other",
                "image_url": m.card.image_url,
                "owned": True,
                "owned_quantity": m.quantity,
                "owned_card_ids": [m.card.id],
                "match_method": "unmatched",
                "ambiguous": False,
                "source_record_id": m.card.catalog_card_id,
            }
            for m in unmatched_cards
        ]

    sort_key = {
        "card_number": lambda i: (i.get("card_number") or "", i.get("player_name") or ""),
        "player": lambda i: (i.get("player_name") or "", i.get("card_number") or ""),
        "team": lambda i: (i.get("team") or "", i.get("card_number") or ""),
        "subset": lambda i: (i.get("subset") or "", i.get("card_number") or ""),
    }.get(sort, lambda i: (i.get("card_number") or "", i.get("player_name") or ""))
    items.sort(key=sort_key)

    page = max(page, 1)
    page_size = min(max(page_size, 1), 200)
    total = len(items)
    start = (page - 1) * page_size
    page_items = items[start : start + page_size]

    available_filters = {
        "base": any((r.checklist_group or "other") == "base" for r in checklist),
        "insert": any((r.checklist_group or "other") == "insert" for r in checklist),
        "parallel": any(bool(r.parallel_name or r.parallel) for r in checklist),
        "rookie": any(bool(r.rookie_card) for r in checklist),
        "autograph": any(bool(r.autograph) for r in checklist),
        "memorabilia": any(bool(r.memorabilia) for r in checklist),
        "numbered": any(bool(r.is_numbered) for r in checklist),
        "team": any(bool((r.team or "").strip()) for r in checklist),
        "subset": any(bool((r.subset_name or r.subset or "").strip()) for r in checklist),
    }

    return {
        "items": page_items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "collection_id": collection.id,
        "card_set_id": card_set.id,
        "available_filters": available_filters,
    }


def link_owned_card(
    db: Session,
    collection_id: str,
    checklist_card_id: str,
    owned_card_id: str,
) -> Dict[str, Any]:
    collection, card_set = resolve_set_collection(db, collection_id)
    if not card_set or not card_set.catalog_set_id:
        raise HTTPException(status_code=400, detail="Checklist not imported")

    checklist_card = db.get(CatalogCard, checklist_card_id)
    if checklist_card is None or checklist_card.catalog_set_id != card_set.catalog_set_id:
        raise HTTPException(status_code=404, detail="Checklist card not found")

    from app.models.card import Card

    card = db.get(Card, owned_card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Owned card not found")

    scope = set(matching.collection_scope_ids(db, collection))
    if card.collection_id not in scope:
        raise HTTPException(
            status_code=400,
            detail="Owned card is outside this set collection scope",
        )

    existing = db.scalars(
        select(CardChecklistLink).where(CardChecklistLink.card_id == owned_card_id)
    ).first()
    if existing:
        existing.catalog_card_id = checklist_card_id
        existing.collection_id = collection.id
        existing.match_method = "manual"
        existing.is_manual = True
    else:
        db.add(
            CardChecklistLink(
                card_id=owned_card_id,
                catalog_card_id=checklist_card_id,
                collection_id=collection.id,
                match_method="manual",
                is_manual=True,
            )
        )
    db.commit()
    return compute_progress(db, collection_id)


def unlink_owned_card(
    db: Session,
    collection_id: str,
    checklist_card_id: str,
    owned_card_id: str,
) -> Dict[str, Any]:
    link = db.scalars(
        select(CardChecklistLink).where(
            CardChecklistLink.collection_id == collection_id,
            CardChecklistLink.catalog_card_id == checklist_card_id,
            CardChecklistLink.card_id == owned_card_id,
        )
    ).first()
    if link is None:
        raise HTTPException(status_code=404, detail="Link not found")
    db.delete(link)
    db.commit()
    return compute_progress(db, collection_id)


def progress_overview(db: Session) -> Dict[str, Any]:
    """Aggregate progress for all set-backed collections with imported checklists."""
    sets = list(
        db.scalars(
            select(Collection).where(
                Collection.collection_type == "set",
                Collection.card_set_id.is_not(None),
            )
        ).all()
    )
    tracked: List[Dict[str, Any]] = []
    total_missing = 0
    most_complete: Optional[Dict[str, Any]] = None
    for collection in sets:
        card_set = (
            db.get(CardSet, collection.card_set_id) if collection.card_set_id else None
        )
        if card_set is None or not card_set.catalog_set_id:
            continue
        progress = compute_progress(db, collection.id)
        base = progress["groups"]["base"]
        full = progress["full_release"]
        entry = {
            "collection_id": collection.id,
            "collection_name": collection.name,
            "card_set_id": card_set.id,
            "display_name": card_set.display_name or collection.name,
            "base_owned": base["owned"],
            "base_total": base["total"],
            "base_percentage": base["percentage"],
            "full_owned": full["owned"],
            "full_total": full["total"],
            "full_percentage": full["percentage"],
            "missing_count": progress["missing_count"],
            "completion_percentage": progress["completion_percentage"],
        }
        tracked.append(entry)
        total_missing += int(progress["missing_count"] or 0)
        pct = progress["completion_percentage"]
        if pct is not None:
            if most_complete is None or (
                most_complete.get("completion_percentage") or -1
            ) < pct:
                most_complete = entry

    in_progress = [
        t
        for t in tracked
        if t["completion_percentage"] is not None and t["completion_percentage"] < 100
    ]
    in_progress.sort(
        key=lambda t: (-(t["completion_percentage"] or 0), t["collection_name"])
    )

    return {
        "tracked_sets": tracked,
        "sets_in_progress": in_progress,
        "most_complete_set": most_complete,
        "total_missing_across_tracked": total_missing,
        "recently_completed_cards": [],
    }
