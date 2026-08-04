"""Explicit CardSight release checklist import into local CatalogSet."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.integrations.cardsight.client import CardSightClient
from app.integrations.cardsight.exceptions import CardSightError
from app.integrations.cardsight.normalize import dig, extract_list, extract_object
from app.models.card import Sport
from app.models.card_set import CardSet
from app.models.catalog import CatalogCard, CatalogSet
from app.services import api_usage
from app.services import integration_runs as runs
from app.services.checklist_classification import classification_fields

PROVIDER_NAME = "cardsight"
PAGE_SIZE = 100


def _guess_sport(value: Optional[str]) -> Sport:
    text = (value or "").strip().lower()
    if "baseball" in text or text in {"mlb", "base"}:
        return Sport.BASEBALL
    return Sport.BASKETBALL


def _clean(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def preview_checklist_import(
    db: Session,
    card_set: CardSet,
    *,
    client: Optional[CardSightClient] = None,
) -> Dict[str, Any]:
    """Estimate checklist size without importing. Uses one budgeted page fetch."""
    if not card_set.provider_release_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Card set has no provider_release_id",
        )
    active = client or CardSightClient()
    if not active.configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "cardsight_not_configured", "message": "CardSight is not configured"},
        )

    budget = api_usage.budget_status(db)
    api_usage.ensure_budget_available(db)
    payload = active.list_release_cards(
        card_set.provider_release_id,
        limit=1,
    )
    obj = extract_object(payload) if isinstance(payload, dict) else {}
    total = int(dig(obj, "total_count", "totalCount", "total") or 0)
    if total <= 0:
        # Fallback: expected count on CardSet.
        total = int(card_set.expected_card_count or card_set.checklist_card_count or 0)

    estimated_pages = max(math.ceil(total / PAGE_SIZE), 1) if total else 1
    api_usage.record_usage(
        db,
        provider=PROVIDER_NAME,
        operation="checklist_import",
        success=True,
        counted_against_budget=True,
        cache_hit=False,
        response_status=200,
    )
    remaining = api_usage.budget_status(db)["local_calls_remaining"]
    warning = None
    if estimated_pages > remaining:
        warning = (
            f"Import may need about {estimated_pages} API calls but only "
            f"{remaining} remain this month."
        )
    elif total >= 500:
        warning = (
            f"This checklist has about {total} cards and may use "
            f"~{estimated_pages} API calls."
        )

    return {
        "card_set_id": card_set.id,
        "provider_release_id": card_set.provider_release_id,
        "estimated_card_count": total or None,
        "estimated_pages": estimated_pages,
        "page_size": PAGE_SIZE,
        "budget_remaining": remaining,
        "already_imported": bool(card_set.catalog_set_id),
        "existing_card_count": card_set.checklist_card_count,
        "warning": warning,
        "external_call_made": True,
    }


def import_checklist(
    db: Session,
    card_set: CardSet,
    *,
    client: Optional[CardSightClient] = None,
    confirm: bool = False,
) -> Dict[str, Any]:
    """Paginate release cards into a local CatalogSet and link the CardSet."""
    if not confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="confirm=true is required to import a checklist",
        )
    if not card_set.provider_release_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Card set has no provider_release_id",
        )

    active = client or CardSightClient()
    if not active.configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "cardsight_not_configured", "message": "CardSight is not configured"},
        )

    run = runs.start_run(
        db,
        integration_name="CardSight Checklist Import",
        integration_type="checklist_import",
        direction="inbound",
        source_system="CardSight",
        target_system="CardVault",
        metadata={
            "card_set_id": card_set.id,
            "release_id": card_set.provider_release_id,
        },
        commit=False,
    )

    try:
        sport = _guess_sport(card_set.sport)
        season = (card_set.year or "unknown").strip() or "unknown"
        manufacturer = (card_set.manufacturer or card_set.brand or "Unknown").strip()
        product_name = (
            card_set.release_name or card_set.display_name or "Release"
        ).strip()

        catalog_set: Optional[CatalogSet] = None
        if card_set.catalog_set_id:
            catalog_set = db.get(CatalogSet, card_set.catalog_set_id)
        if catalog_set is None:
            catalog_set = CatalogSet(
                sport=sport,
                season=season,
                year=_year_int(season),
                manufacturer=manufacturer,
                product_name=product_name,
                release_name=card_set.release_name,
                source_name="CardSight Release Checklist",
                source_url=None,
            )
            db.add(catalog_set)
            db.flush()
        else:
            # Refresh: clear prior rows for reconciliation.
            db.execute(
                delete(CatalogCard).where(CatalogCard.catalog_set_id == catalog_set.id)
            )

        created = 0
        skipped = 0
        pages = 0
        skip = 0
        total_reported: Optional[int] = None
        seen_ids: set[str] = set()

        while True:
            api_usage.ensure_budget_available(db)
            # CardSight uses skip/take; list_release_cards currently only passes take.
            payload = active.request(
                "GET",
                f"/v1/catalog/releases/{card_set.provider_release_id}/cards",
                params={"take": PAGE_SIZE, "limit": PAGE_SIZE, "skip": skip},
            )
            pages += 1
            api_usage.record_usage(
                db,
                provider=PROVIDER_NAME,
                operation="checklist_import",
                success=True,
                counted_against_budget=True,
                cache_hit=False,
                response_status=200,
            )

            obj = extract_object(payload) if isinstance(payload, dict) else {}
            if total_reported is None:
                raw_total = dig(obj, "total_count", "totalCount", "total")
                if raw_total is not None:
                    try:
                        total_reported = int(raw_total)
                    except (TypeError, ValueError):
                        total_reported = None

            items = extract_list(payload)
            if not items:
                break

            for raw in items:
                card_obj = extract_object(raw)
                external_id = _clean(dig(card_obj, "id", "card_id", "cardId", "uuid"))
                player = _clean(
                    dig(card_obj, "name", "player_name", "playerName", "player")
                )
                number = _clean(
                    dig(card_obj, "number", "card_number", "cardNumber")
                ) or ""
                if not player:
                    skipped += 1
                    continue
                if external_id and external_id in seen_ids:
                    skipped += 1
                    continue
                if external_id:
                    seen_ids.add(external_id)

                subset = _clean(dig(card_obj, "setName", "set_name", "subset")) or ""
                team = None
                attrs = card_obj.get("attributes")
                if isinstance(attrs, list):
                    for attr in attrs:
                        text = str(attr).strip()
                        if "-" in text and text.upper() == text and text.upper() != "AUTO":
                            team = text
                            break
                parallel = ""
                parallels = card_obj.get("parallels")
                if isinstance(parallels, list) and parallels:
                    first = parallels[0]
                    if isinstance(first, dict):
                        parallel = _clean(first.get("name")) or ""

                db.add(
                    CatalogCard(
                        catalog_set_id=catalog_set.id,
                        sport=sport,
                        season=season,
                        manufacturer=manufacturer,
                        product_name=product_name,
                        card_number=number,
                        player_name=player,
                        team=team,
                        subset=subset,
                        parallel=parallel,
                        rookie_card=False,
                        autograph=isinstance(attrs, list)
                        and any(str(a).upper() == "AUTO" for a in attrs),
                        memorabilia=False,
                        variation="",
                        source_record_id=external_id,
                        **classification_fields(
                            card_number=number,
                            player_name=player,
                            team=team,
                            subset=subset,
                            parallel=parallel,
                        ),
                    )
                )
                created += 1

            if len(items) < PAGE_SIZE:
                break
            skip += PAGE_SIZE
            if total_reported is not None and skip >= total_reported:
                break
            # Soft safety: never burn the entire monthly budget in one import.
            remaining = api_usage.budget_status(db)["local_calls_remaining"]
            if remaining <= 0:
                break

        now = datetime.now(timezone.utc)
        card_set.catalog_set_id = catalog_set.id
        card_set.checklist_card_count = created
        if card_set.checklist_imported_at is None:
            card_set.checklist_imported_at = now
        card_set.checklist_last_refreshed_at = now
        card_set.checklist_source_type = "cardsight"
        if card_set.expected_card_count is None and total_reported:
            card_set.expected_card_count = total_reported

        runs.update_counts(
            db,
            run,
            received_count=created + skipped,
            created_count=created,
            skipped_count=skipped,
            commit=False,
        )
        runs.complete_run(
            db,
            run,
            metadata={
                "pages": pages,
                "created": created,
                "skipped": skipped,
                "total_reported": total_reported,
            },
            commit=True,
        )
        db.commit()
        db.refresh(card_set)

        return {
            "card_set_id": card_set.id,
            "catalog_set_id": catalog_set.id,
            "cards_imported": created,
            "cards_skipped": skipped,
            "pages_fetched": pages,
            "total_reported": total_reported,
            "checklist_imported_at": card_set.checklist_imported_at,
            "checklist_last_refreshed_at": card_set.checklist_last_refreshed_at,
            "external_call_made": pages > 0,
        }
    except CardSightError as exc:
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
        runs.fail_run(db, run, error_summary="checklist_import_failed", commit=True)
        raise
    except Exception as exc:  # noqa: BLE001
        runs.fail_run(db, run, error_summary=str(exc), commit=True)
        raise


def _year_int(season: str) -> Optional[int]:
    try:
        return int(str(season).split("-")[0].split("/")[0])
    except ValueError:
        return None
