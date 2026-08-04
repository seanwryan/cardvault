"""Card set registry: local search, CardSight search, find-or-create."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.cardsight.client import CardSightClient
from app.integrations.cardsight.exceptions import CardSightError
from app.integrations.cardsight.normalize import dig, extract_list, extract_object
from app.models.card_set import CardSet
from app.models.collection import Collection
from app.schemas.card_set import (
    CardSetSearchItem,
    CardSetSearchResponse,
    CreateCollectionFromCardSetRequest,
    ManualCardSetCreateRequest,
)
from app.services import api_usage, provider_cache
from app.services import card_set_enrichment as enrichment_service
from app.services import integration_runs as runs
from app.services.collections import _validate_parent_assignment, get_collection

PROVIDER_NAME = "cardsight"
SENSITIVE_META_KEYS = {
    "api_key",
    "apikey",
    "authorization",
    "auth",
    "token",
    "secret",
    "password",
    "x-api-key",
}


def _clean(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _as_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value)))
    except (TypeError, ValueError):
        return None


def _sanitize_meta(meta: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not meta:
        return None
    cleaned: Dict[str, Any] = {}
    for key, value in meta.items():
        if str(key).lower() in SENSITIVE_META_KEYS:
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            cleaned[key] = value
        elif isinstance(value, dict):
            nested = _sanitize_meta(value)
            if nested:
                cleaned[key] = nested
    # Keep metadata small.
    encoded = json.dumps(cleaned, default=str)
    if len(encoded) > 2000:
        return {k: cleaned[k] for k in list(cleaned)[:8]}
    return cleaned


def card_set_to_search_item(card_set: CardSet) -> CardSetSearchItem:
    kind = "release" if card_set.provider_release_id else "set"
    return CardSetSearchItem(
        id=card_set.id,
        provider=card_set.provider,
        provider_set_id=card_set.provider_set_id,
        provider_release_id=card_set.provider_release_id,
        display_name=card_set.display_name,
        canonical_name=card_set.canonical_name,
        year=card_set.year,
        sport=card_set.sport,
        league=card_set.league,
        manufacturer=card_set.manufacturer,
        brand=card_set.brand,
        set_name=card_set.set_name,
        release_name=card_set.release_name,
        expected_card_count=card_set.expected_card_count,
        image_url=card_set.image_url,
        is_local=True,
        result_kind=kind,
        catalog_set_id=card_set.catalog_set_id,
        checklist_card_count=card_set.checklist_card_count,
        checklist_imported=bool(card_set.catalog_set_id),
    )


def search_local_card_sets(
    db: Session,
    query: str,
    *,
    limit: int = 20,
) -> CardSetSearchResponse:
    limit = min(max(limit, 1), 50)
    q = query.strip()
    if len(q) < 1:
        return CardSetSearchResponse(items=[], provider="local")

    pattern = f"%{q}%"
    stmt = (
        select(CardSet)
        .where(
            or_(
                CardSet.canonical_name.ilike(pattern),
                CardSet.display_name.ilike(pattern),
                CardSet.year.ilike(pattern),
                CardSet.manufacturer.ilike(pattern),
                CardSet.brand.ilike(pattern),
                CardSet.set_name.ilike(pattern),
                CardSet.release_name.ilike(pattern),
                CardSet.sport.ilike(pattern),
                CardSet.league.ilike(pattern),
            )
        )
        .order_by(CardSet.display_name.asc())
        .limit(limit)
    )
    rows = list(db.scalars(stmt).all())
    return CardSetSearchResponse(
        items=[card_set_to_search_item(row) for row in rows],
        provider="local",
        cached=False,
        external_call_made=False,
    )


def _normalize_external_item(raw: Any, *, prefer_kind: str = "release") -> Optional[CardSetSearchItem]:
    obj = extract_object(raw)
    if not obj:
        return None

    type_hint = str(dig(obj, "type", "entity_type", "entityType", "kind") or "").lower()
    if type_hint in {"card", "parallel"}:
        return None

    release_id = _clean(
        dig(obj, "release_id", "releaseId", "release.id", "release_uuid", "releaseUuid")
    )
    set_id = _clean(dig(obj, "set_id", "setId", "set.id", "set_uuid", "setUuid"))
    entity_id = _clean(dig(obj, "id", "uuid"))

    if "release" in type_hint or (prefer_kind == "release" and "set" not in type_hint):
        release_id = release_id or entity_id
    elif "set" in type_hint:
        set_id = set_id or entity_id
    else:
        # Untyped payloads: prefer treating as release when only one id exists.
        if release_id is None and set_id is None:
            release_id = entity_id

    display = _clean(
        dig(
            obj,
            "display_name",
            "displayName",
            "name",
            "title",
            "release_name",
            "releaseName",
            "release.name",
            "set_name",
            "setName",
            "set.name",
        )
    )
    if not display:
        return None

    year = _clean(dig(obj, "year", "season", "release_year", "releaseYear", "release.year"))
    manufacturer = _clean(
        dig(obj, "manufacturer", "brand_manufacturer", "release.manufacturer", "set.manufacturer")
    )
    brand = _clean(dig(obj, "brand", "product", "product_name", "productName", "set.brand"))
    set_name = _clean(dig(obj, "set_name", "setName", "set.name"))
    release_name = _clean(dig(obj, "release_name", "releaseName", "release.name"))
    sport = _clean(dig(obj, "sport", "segment", "sport_name", "sportName", "category"))
    league = _clean(dig(obj, "league", "league_name", "leagueName"))
    expected = _as_int(
        dig(
            obj,
            "expected_card_count",
            "expectedCardCount",
            "card_count",
            "cardCount",
            "total_cards",
            "totalCards",
        )
    )
    image = _clean(
        dig(obj, "image_url", "imageUrl", "image", "thumbnail", "thumbnail_url", "thumbnailUrl")
    )

    kind = "release" if release_id else "set"
    if "set" in type_hint and "release" not in type_hint:
        kind = "set"
    if "release" in type_hint:
        kind = "release"

    return CardSetSearchItem(
        provider=PROVIDER_NAME,
        provider_set_id=set_id,
        provider_release_id=release_id,
        display_name=display,
        canonical_name=display,
        year=year,
        sport=sport,
        league=league,
        manufacturer=manufacturer,
        brand=brand,
        set_name=set_name or brand,
        release_name=release_name or (display if kind == "release" else None),
        expected_card_count=expected,
        image_url=image,
        is_local=False,
        result_kind=kind,
        provider_metadata=_sanitize_meta({"type": type_hint or kind}),
    )


def _identity_key(item: CardSetSearchItem) -> str:
    if item.provider_release_id:
        return f"release:{item.provider}:{item.provider_release_id}".lower()
    if item.provider_set_id:
        return f"set:{item.provider}:{item.provider_set_id}".lower()
    parts = [
        item.year or "",
        item.manufacturer or "",
        item.release_name or item.set_name or item.display_name,
        item.sport or "",
    ]
    return "name:" + "|".join(p.strip().lower() for p in parts)


def _dedupe_results(items: List[CardSetSearchItem]) -> List[CardSetSearchItem]:
    seen: Set[str] = set()
    out: List[CardSetSearchItem] = []
    # Prefer releases first.
    ordered = sorted(items, key=lambda i: 0 if i.result_kind == "release" else 1)
    for item in ordered:
        key = _identity_key(item)
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def search_cardsight_sets(
    db: Session,
    query: str,
    *,
    limit: int = 15,
    client: Optional[CardSightClient] = None,
) -> CardSetSearchResponse:
    """Explicit CardSight set/release search with cache and budget."""
    limit = min(max(limit, 1), 20)
    q = query.strip()
    if len(q) < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query must be at least 3 characters for CardSight set search",
        )

    settings = get_settings()
    budget = api_usage.budget_status(db)
    active_client = client or CardSightClient()
    if not active_client.configured:
        return CardSetSearchResponse(
            items=[],
            provider=PROVIDER_NAME,
            cached=False,
            external_call_made=False,
            budget_remaining=budget["local_calls_remaining"],
            warning="cardsight_not_configured",
        )

    cache_key = provider_cache.fingerprint("set_search", provider_cache.normalize_query(q), limit)
    cached = provider_cache.read_cache_json(
        db,
        provider=PROVIDER_NAME,
        operation="set_search",
        cache_key=cache_key,
    )
    if cached is not None:
        api_usage.record_usage(
            db,
            provider=PROVIDER_NAME,
            operation="set_search",
            success=True,
            counted_against_budget=False,
            cache_hit=True,
            request_fingerprint=cache_key,
        )
        items = [CardSetSearchItem.model_validate(item) for item in cached.get("items", [])]
        return CardSetSearchResponse(
            items=items,
            provider=PROVIDER_NAME,
            cached=True,
            external_call_made=False,
            budget_remaining=budget["local_calls_remaining"],
        )

    run = runs.start_run(
        db,
        integration_name="CardSight Set Search",
        integration_type="set_lookup",
        direction="inbound",
        source_system="CardSight",
        target_system="CardVault",
        metadata={"query": q, "limit": limit},
        commit=False,
    )

    try:
        api_usage.ensure_budget_available(db)
        # Prefer releases endpoint; fall back to global catalog search.
        payload = active_client.search_releases(q, limit=limit)
        raw_items = extract_list(payload)
        kind = "release"
        if not raw_items:
            payload = active_client.search_catalog(q, limit=limit)
            raw_items = extract_list(payload)
            kind = "mixed"

        normalized: List[CardSetSearchItem] = []
        malformed = 0
        for raw in raw_items:
            item = _normalize_external_item(raw, prefer_kind="release" if kind == "release" else "set")
            if item is None:
                malformed += 1
                continue
            normalized.append(item)

        normalized = _dedupe_results(normalized)[:limit]
        provider_cache.write_cache_json(
            db,
            provider=PROVIDER_NAME,
            operation="set_search",
            cache_key=cache_key,
            payload={"items": [item.model_dump() for item in normalized]},
            ttl=timedelta(hours=settings.cardsight_search_cache_hours),
        )
        api_usage.record_usage(
            db,
            provider=PROVIDER_NAME,
            operation="set_search",
            success=True,
            counted_against_budget=True,
            cache_hit=False,
            response_status=200,
            request_fingerprint=cache_key,
        )
        runs.update_counts(
            db,
            run,
            received_count=len(raw_items),
            created_count=len(normalized),
            skipped_count=malformed,
            commit=False,
        )
        runs.complete_run(
            db,
            run,
            metadata={"cached": False, "query": q, "result_count": len(normalized)},
            commit=True,
        )
        remaining = api_usage.budget_status(db)["local_calls_remaining"]
        return CardSetSearchResponse(
            items=normalized,
            provider=PROVIDER_NAME,
            cached=False,
            external_call_made=True,
            budget_remaining=remaining,
        )
    except CardSightError as exc:
        api_usage.record_usage(
            db,
            provider=PROVIDER_NAME,
            operation="set_search",
            success=False,
            counted_against_budget=exc.code != "cardsight_monthly_budget_reached"
            and exc.code != "cardsight_not_configured",
            cache_hit=False,
            response_status=exc.status_code,
            request_fingerprint=cache_key,
            error_code=exc.code,
        )
        runs.fail_run(db, run, error_summary=exc.message, commit=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE
            if exc.code in {"cardsight_unavailable", "cardsight_authentication_failed"}
            else status.HTTP_429_TOO_MANY_REQUESTS
            if exc.code in {"cardsight_monthly_budget_reached", "cardsight_rate_limited"}
            else status.HTTP_400_BAD_REQUEST,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    except Exception as exc:  # noqa: BLE001
        runs.fail_run(db, run, error_summary=str(exc), commit=True)
        raise


def find_card_set(
    db: Session,
    *,
    provider: str,
    provider_release_id: Optional[str],
    provider_set_id: Optional[str],
) -> Optional[CardSet]:
    if provider_release_id:
        found = db.scalars(
            select(CardSet).where(
                CardSet.provider == provider,
                CardSet.provider_release_id == provider_release_id,
            )
        ).first()
        if found:
            return found
    if provider_set_id:
        return db.scalars(
            select(CardSet).where(
                CardSet.provider == provider,
                CardSet.provider_set_id == provider_set_id,
            )
        ).first()
    return None


def find_or_create_card_set(
    db: Session,
    payload: CreateCollectionFromCardSetRequest,
    *,
    commit: bool = False,
) -> CardSet:
    existing = find_card_set(
        db,
        provider=payload.provider,
        provider_release_id=payload.provider_release_id,
        provider_set_id=payload.provider_set_id,
    )
    if existing is not None:
        return existing

    provider_set_id = payload.provider_set_id
    provider_release_id = payload.provider_release_id
    if payload.provider == "manual" and not provider_set_id and not provider_release_id:
        provider_set_id = f"manual-{uuid.uuid4()}"

    if not provider_set_id and not provider_release_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="provider_set_id or provider_release_id is required",
        )

    canonical = payload.display_name.strip()
    card_set = CardSet(
        provider=payload.provider,
        provider_set_id=provider_set_id,
        provider_release_id=provider_release_id,
        canonical_name=canonical,
        display_name=canonical,
        year=payload.year,
        sport=payload.sport,
        league=payload.league,
        manufacturer=payload.manufacturer,
        brand=payload.brand,
        set_name=payload.set_name,
        release_name=payload.release_name,
        expected_card_count=payload.expected_card_count,
        image_url=payload.image_url,
        source_metadata_json=json.dumps(_sanitize_meta(payload.provider_metadata), default=str)
        if payload.provider_metadata
        else None,
        last_synced_at=datetime.now(timezone.utc)
        if payload.provider == PROVIDER_NAME
        else None,
    )
    db.add(card_set)
    if commit:
        db.commit()
        db.refresh(card_set)
    else:
        db.flush()
    return card_set


def create_collection_from_card_set(
    db: Session,
    payload: CreateCollectionFromCardSetRequest,
) -> dict:
    """Transactional: find/create CardSet + create set-backed Collection."""
    _validate_parent_assignment(db, collection_id=None, parent_id=payload.parent_id)

    card_set = find_or_create_card_set(db, payload, commit=False)

    existing = db.scalars(
        select(Collection).where(
            Collection.parent_id == payload.parent_id,
            Collection.card_set_id == card_set.id,
        )
    ).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "duplicate_set_collection",
                "message": (
                    f"A collection for '{card_set.display_name}' already exists "
                    "under this parent."
                ),
                "existing_collection_id": existing.id,
            },
        )

    collection = Collection(
        name=payload.display_name.strip()[:255],
        description=payload.description,
        parent_id=payload.parent_id,
        card_set_id=card_set.id,
        collection_type="set",
    )
    db.add(collection)
    db.commit()
    db.refresh(collection)
    db.refresh(card_set)

    # One-time enrichment when important metadata is missing (not on every load).
    if enrichment_service.card_set_needs_enrichment(card_set):
        try:
            enrichment_service.enrich_card_set(
                db,
                card_set,
                force=False,
                commit=True,
            )
            db.refresh(card_set)
        except Exception:  # noqa: BLE001 — create must succeed even if enrichment fails
            pass

    return {
        "collection": get_collection(db, collection.id),
        "card_set": card_set,
    }


def create_manual_set_collection(
    db: Session,
    payload: ManualCardSetCreateRequest,
) -> dict:
    request = CreateCollectionFromCardSetRequest(
        parent_id=payload.parent_id,
        provider="manual",
        display_name=payload.display_name,
        year=payload.year,
        sport=payload.sport,
        league=payload.league,
        manufacturer=payload.manufacturer,
        brand=payload.brand,
        expected_card_count=payload.expected_card_count,
        description=payload.description,
        set_name=payload.display_name,
    )
    return create_collection_from_card_set(db, request)
