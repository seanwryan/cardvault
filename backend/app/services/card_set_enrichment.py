"""Enrich CardSet metadata from CardSight release-detail (budgeted, cached)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.cardsight.client import CardSightClient
from app.integrations.cardsight.exceptions import CardSightError
from app.integrations.cardsight.normalize import dig, extract_list, extract_object
from app.models.card_set import CardSet
from app.schemas.card_set import CardSetResponse, CardSetUpdateRequest
from app.services import api_usage, provider_cache
from app.services import integration_runs as runs

PROVIDER_NAME = "cardsight"

IMPORTANT_FIELDS = (
    "year",
    "manufacturer",
    "brand",
    "sport",
    "league",
    "canonical_name",
    "expected_card_count",
)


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


def _keep_local(local: Any, incoming: Any) -> Any:
    """Never replace a populated local value with a blank provider value."""
    if incoming is None:
        return local
    if isinstance(incoming, str) and not incoming.strip():
        return local
    if local is None:
        return incoming
    if isinstance(local, str) and not local.strip():
        return incoming
    return local


def card_set_needs_enrichment(card_set: CardSet) -> bool:
    if card_set.provider != PROVIDER_NAME:
        return False
    if not card_set.provider_release_id:
        return False
    return any(
        getattr(card_set, field) in (None, "")
        for field in ("manufacturer", "year", "sport", "expected_card_count", "brand")
    )


def card_set_to_response(card_set: CardSet) -> CardSetResponse:
    kind = "release" if card_set.provider_release_id else "set"
    return CardSetResponse(
        id=card_set.id,
        provider=card_set.provider,
        provider_set_id=card_set.provider_set_id,
        provider_release_id=card_set.provider_release_id,
        canonical_name=card_set.canonical_name,
        display_name=card_set.display_name,
        year=card_set.year,
        sport=card_set.sport,
        league=card_set.league,
        manufacturer=card_set.manufacturer,
        brand=card_set.brand,
        set_name=card_set.set_name,
        release_name=card_set.release_name,
        description=card_set.description,
        expected_card_count=card_set.expected_card_count,
        image_url=card_set.image_url,
        source_url=card_set.source_url,
        last_synced_at=card_set.last_synced_at,
        catalog_set_id=card_set.catalog_set_id,
        checklist_card_count=card_set.checklist_card_count,
        checklist_imported_at=card_set.checklist_imported_at,
        checklist_last_refreshed_at=card_set.checklist_last_refreshed_at,
        checklist_source_type=card_set.checklist_source_type,
        checklist_source_file_name=card_set.checklist_source_file_name,
        checklist_source_file_format=card_set.checklist_source_file_format,
        checklist_source_label=card_set.checklist_source_label,
        checklist_source_sheet_names=card_set.checklist_source_sheet_names,
        checklist_import_mode=card_set.checklist_import_mode,
        checklist_skipped_row_count=card_set.checklist_skipped_row_count,
        created_at=card_set.created_at,
        updated_at=card_set.updated_at,
        is_local=True,
        result_kind=kind,
    )


def snapshot_card_set(card_set: CardSet) -> Dict[str, Any]:
    return {
        "id": card_set.id,
        "display_name": card_set.display_name,
        "canonical_name": card_set.canonical_name,
        "year": card_set.year,
        "manufacturer": card_set.manufacturer,
        "brand": card_set.brand,
        "sport": card_set.sport,
        "league": card_set.league,
        "set_name": card_set.set_name,
        "release_name": card_set.release_name,
        "expected_card_count": card_set.expected_card_count,
        "provider_release_id": card_set.provider_release_id,
    }


def _lookup_name_from_list(payload: Any, target_id: Optional[str], *list_keys: str) -> Optional[str]:
    if not target_id:
        return None
    items: List[Any] = []
    if isinstance(payload, dict):
        for key in list_keys:
            value = payload.get(key)
            if isinstance(value, list):
                items = value
                break
        if not items:
            items = extract_list(payload)
    elif isinstance(payload, list):
        items = payload
    for item in items:
        if not isinstance(item, dict):
            continue
        item_id = _clean(dig(item, "id", "uuid"))
        if item_id and item_id.lower() == target_id.lower():
            return _clean(dig(item, "name", "display_name", "displayName", "shortname"))
    return None


def _expected_count_from_release(obj: Dict[str, Any]) -> Optional[int]:
    direct = _as_int(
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
    if direct is not None:
        return direct
    sets = obj.get("sets")
    if not isinstance(sets, list):
        return None
    total = 0
    found = False
    for item in sets:
        if not isinstance(item, dict):
            continue
        count = _as_int(item.get("cardCount") or item.get("card_count"))
        if count is not None:
            total += count
            found = True
    return total if found else None


def normalize_release_detail(
    payload: Any,
    *,
    manufacturers_payload: Any = None,
    segments_payload: Any = None,
) -> Dict[str, Any]:
    """Normalize release-detail JSON into CardSet field candidates."""
    obj = extract_object(payload)
    manufacturer_id = _clean(dig(obj, "manufacturerId", "manufacturer_id", "manufacturer.id"))
    segment_id = _clean(dig(obj, "segmentId", "segment_id", "segment.id"))

    manufacturer = _clean(
        dig(obj, "manufacturer", "manufacturer.name", "brand_manufacturer")
    ) or _lookup_name_from_list(
        manufacturers_payload, manufacturer_id, "manufacturers", "data", "results"
    )
    sport = _clean(dig(obj, "sport", "segment", "sport_name", "sportName")) or _lookup_name_from_list(
        segments_payload, segment_id, "segments", "data", "results"
    )
    league = _clean(dig(obj, "league", "league_name", "leagueName"))
    year = _clean(dig(obj, "year", "season", "release_year", "releaseYear"))
    name = _clean(dig(obj, "name", "display_name", "displayName", "title", "release_name", "releaseName"))
    brand = _clean(dig(obj, "brand", "product", "product_name", "productName")) or name
    image = _clean(
        dig(obj, "image_url", "imageUrl", "image", "thumbnail", "thumbnail_url", "thumbnailUrl")
    )

    return {
        "year": year,
        "manufacturer": manufacturer,
        "brand": brand,
        "sport": sport,
        "league": league,
        "canonical_name": name,
        "release_name": name,
        "set_name": brand or name,
        "expected_card_count": _expected_count_from_release(obj),
        "image_url": image,
        "provider_metadata": {
            "manufacturer_id": manufacturer_id,
            "segment_id": segment_id,
            "raw_keys": sorted(obj.keys()) if isinstance(obj, dict) else [],
        },
    }


def apply_normalized_to_card_set(
    card_set: CardSet,
    normalized: Dict[str, Any],
    *,
    overwrite_blank_only: bool = True,
) -> List[str]:
    """Merge normalized provider fields onto a CardSet. Returns changed field names."""
    changed: List[str] = []

    def assign(field: str, value: Any) -> None:
        current = getattr(card_set, field)
        if overwrite_blank_only:
            next_value = _keep_local(current, value)
        else:
            next_value = value if value is not None else current
        if next_value != current:
            setattr(card_set, field, next_value)
            changed.append(field)

    for field in (
        "year",
        "manufacturer",
        "brand",
        "sport",
        "league",
        "release_name",
        "set_name",
        "expected_card_count",
        "image_url",
    ):
        if field in normalized:
            assign(field, normalized.get(field))

    if normalized.get("canonical_name"):
        # Keep display_name stable unless blank; still upgrade canonical when blank.
        assign("canonical_name", normalized.get("canonical_name"))
        if not (card_set.display_name or "").strip():
            assign("display_name", normalized.get("canonical_name"))

    meta = normalized.get("provider_metadata")
    if isinstance(meta, dict) and meta:
        existing: Dict[str, Any] = {}
        if card_set.source_metadata_json:
            try:
                parsed = json.loads(card_set.source_metadata_json)
                if isinstance(parsed, dict):
                    existing = parsed
            except json.JSONDecodeError:
                existing = {}
        merged = {**existing, **meta}
        encoded = json.dumps(merged, default=str)
        if encoded != (card_set.source_metadata_json or ""):
            card_set.source_metadata_json = encoded
            changed.append("source_metadata_json")

    if changed:
        card_set.last_synced_at = datetime.now(timezone.utc)
    return changed


def _read_reference_cache(db: Session, operation: str) -> Any:
    cached = provider_cache.read_cache_json(
        db,
        provider=PROVIDER_NAME,
        operation=operation,
        cache_key=provider_cache.fingerprint(operation, "all"),
    )
    return cached


def _write_reference_cache(db: Session, operation: str, payload: Any) -> None:
    settings = get_settings()
    provider_cache.write_cache_json(
        db,
        provider=PROVIDER_NAME,
        operation=operation,
        cache_key=provider_cache.fingerprint(operation, "all"),
        payload=payload,
        ttl=timedelta(hours=settings.cardsight_search_cache_hours),
    )


def fetch_release_enrichment_payloads(
    db: Session,
    release_id: str,
    *,
    client: Optional[CardSightClient] = None,
) -> Tuple[Dict[str, Any], bool, Dict[str, Any]]:
    """Return (normalized fields, external_call_made, raw_provider_fields)."""
    settings = get_settings()
    active = client or CardSightClient()
    if not active.configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "cardsight_not_configured", "message": "CardSight is not configured"},
        )

    cache_key = provider_cache.fingerprint("release_detail", release_id)
    cached = provider_cache.read_cache_json(
        db,
        provider=PROVIDER_NAME,
        operation="release_detail",
        cache_key=cache_key,
    )
    manufacturers = _read_reference_cache(db, "manufacturers_list")
    segments = _read_reference_cache(db, "segments_list")

    external_call = False
    release_payload: Any

    if cached is not None:
        release_payload = cached.get("release")
        manufacturers = cached.get("manufacturers", manufacturers)
        segments = cached.get("segments", segments)
        api_usage.record_usage(
            db,
            provider=PROVIDER_NAME,
            operation="release_detail",
            success=True,
            counted_against_budget=False,
            cache_hit=True,
            request_fingerprint=cache_key,
        )
    else:
        api_usage.ensure_budget_available(db)
        release_payload = active.get_release(release_id)
        external_call = True
        # Resolve manufacturer/segment names when detail only has IDs.
        obj = extract_object(release_payload)
        needs_manufacturer = not _clean(dig(obj, "manufacturer", "manufacturer.name"))
        needs_segment = not _clean(dig(obj, "sport", "segment", "sport_name"))
        if needs_manufacturer and manufacturers is None:
            api_usage.ensure_budget_available(db)
            manufacturers = active.list_manufacturers(limit=100)
            _write_reference_cache(db, "manufacturers_list", manufacturers)
            external_call = True
            api_usage.record_usage(
                db,
                provider=PROVIDER_NAME,
                operation="manufacturers_list",
                success=True,
                counted_against_budget=True,
                cache_hit=False,
                response_status=200,
                request_fingerprint=provider_cache.fingerprint("manufacturers_list", "all"),
            )
        if needs_segment and segments is None:
            api_usage.ensure_budget_available(db)
            segments = active.list_segments(limit=100)
            _write_reference_cache(db, "segments_list", segments)
            external_call = True
            api_usage.record_usage(
                db,
                provider=PROVIDER_NAME,
                operation="segments_list",
                success=True,
                counted_against_budget=True,
                cache_hit=False,
                response_status=200,
                request_fingerprint=provider_cache.fingerprint("segments_list", "all"),
            )

        provider_cache.write_cache_json(
            db,
            provider=PROVIDER_NAME,
            operation="release_detail",
            cache_key=cache_key,
            payload={
                "release": release_payload,
                "manufacturers": manufacturers,
                "segments": segments,
            },
            ttl=timedelta(hours=settings.cardsight_search_cache_hours),
        )
        api_usage.record_usage(
            db,
            provider=PROVIDER_NAME,
            operation="release_detail",
            success=True,
            counted_against_budget=True,
            cache_hit=False,
            response_status=200,
            request_fingerprint=cache_key,
        )

    normalized = normalize_release_detail(
        release_payload,
        manufacturers_payload=manufacturers,
        segments_payload=segments,
    )
    raw_fields = {
        "year": dig(extract_object(release_payload), "year"),
        "name": dig(extract_object(release_payload), "name"),
        "manufacturerId": dig(extract_object(release_payload), "manufacturerId"),
        "segmentId": dig(extract_object(release_payload), "segmentId"),
        "sets_count": len(extract_object(release_payload).get("sets") or [])
        if isinstance(extract_object(release_payload).get("sets"), list)
        else 0,
    }
    return normalized, external_call, raw_fields


def enrich_card_set(
    db: Session,
    card_set: CardSet,
    *,
    client: Optional[CardSightClient] = None,
    force: bool = False,
    commit: bool = True,
) -> Dict[str, Any]:
    """Enrich one CardSet from provider release detail."""
    before = snapshot_card_set(card_set)
    if card_set.provider != PROVIDER_NAME or not card_set.provider_release_id:
        return {
            "card_set": card_set_to_response(card_set),
            "before": before,
            "after": before,
            "provider_response_fields": {},
            "normalized": {},
            "changed_fields": [],
            "external_call_made": False,
            "skipped": True,
            "skip_reason": "not_cardsight_release",
        }

    if not force and not card_set_needs_enrichment(card_set):
        return {
            "card_set": card_set_to_response(card_set),
            "before": before,
            "after": before,
            "provider_response_fields": {},
            "normalized": {},
            "changed_fields": [],
            "external_call_made": False,
            "skipped": True,
            "skip_reason": "already_populated",
        }

    run = runs.start_run(
        db,
        integration_name="CardSight Release Enrichment",
        integration_type="set_enrichment",
        direction="inbound",
        source_system="CardSight",
        target_system="CardVault",
        metadata={"card_set_id": card_set.id, "release_id": card_set.provider_release_id},
        commit=False,
    )

    try:
        normalized, external_call, raw_fields = fetch_release_enrichment_payloads(
            db,
            card_set.provider_release_id,
            client=client,
        )
        changed = apply_normalized_to_card_set(card_set, normalized)
        runs.update_counts(
            db,
            run,
            received_count=1,
            created_count=len(changed),
            skipped_count=0 if changed else 1,
            commit=False,
        )
        runs.complete_run(
            db,
            run,
            metadata={
                "changed_fields": changed,
                "external_call_made": external_call,
                "cached": not external_call,
            },
            commit=False,
        )
        if commit:
            db.commit()
            db.refresh(card_set)
        else:
            db.flush()

        after = snapshot_card_set(card_set)
        return {
            "card_set": card_set_to_response(card_set),
            "before": before,
            "after": after,
            "provider_response_fields": raw_fields,
            "normalized": {k: normalized.get(k) for k in IMPORTANT_FIELDS},
            "changed_fields": changed,
            "external_call_made": external_call,
            "skipped": False,
            "skip_reason": None,
        }
    except CardSightError as exc:
        api_usage.record_usage(
            db,
            provider=PROVIDER_NAME,
            operation="release_detail",
            success=False,
            counted_against_budget=exc.code
            not in {"cardsight_monthly_budget_reached", "cardsight_not_configured"},
            cache_hit=False,
            response_status=exc.status_code,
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
    except HTTPException:
        runs.fail_run(db, run, error_summary="enrichment_failed", commit=True)
        raise
    except Exception as exc:  # noqa: BLE001
        runs.fail_run(db, run, error_summary=str(exc), commit=True)
        raise


def update_card_set_manual(
    db: Session,
    card_set: CardSet,
    payload: CardSetUpdateRequest,
) -> CardSet:
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        if key == "display_name" and value:
            card_set.display_name = value
            if not card_set.canonical_name:
                card_set.canonical_name = value
            continue
        setattr(card_set, key, value)
    db.commit()
    db.refresh(card_set)
    return card_set


def get_card_set_or_404(db: Session, card_set_id: str) -> CardSet:
    card_set = db.get(CardSet, card_set_id)
    if card_set is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Card set not found",
        )
    return card_set
