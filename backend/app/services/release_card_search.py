"""Release-scoped catalog card search (checklist lookup, not full import)."""

from __future__ import annotations

from datetime import timedelta
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.card_catalog.base import CatalogCard
from app.integrations.cardsight.client import CardSightClient
from app.integrations.cardsight.exceptions import CardSightError
from app.integrations.cardsight.normalize import normalize_catalog_results
from app.models.card import Sport
from app.models.card_set import CardSet
from app.models.catalog import CatalogCard as LocalCatalogCard
from app.services import api_usage, provider_cache
from app.services import integration_runs as runs

PROVIDER_NAME = "cardsight"


def _eligible(player_name: str, card_number: str) -> bool:
    player = player_name.strip()
    number = card_number.strip()
    return len(player) >= 2 or len(number) >= 1


def _release_cache_key(release_id: str, player: str, number: str) -> str:
    return provider_cache.fingerprint(
        "release_card_search",
        release_id,
        provider_cache.normalize_query(player),
        provider_cache.normalize_card_number(number),
    )


def search_local_checklist_cards(
    db: Session,
    card_set: CardSet,
    *,
    player_name: str = "",
    card_number: str = "",
    limit: int = 20,
) -> dict:
    """Search an imported local checklist linked to this CardSet (no CardSight)."""
    if not card_set.catalog_set_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Card set has no imported checklist",
        )

    player = provider_cache.normalize_query(player_name)
    number = provider_cache.normalize_card_number(card_number)
    if not _eligible(player_name, card_number):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Provide a player name with at least 2 characters "
                "or a non-empty card number"
            ),
        )

    stmt = select(LocalCatalogCard).where(
        LocalCatalogCard.catalog_set_id == card_set.catalog_set_id
    )
    filters = []
    if len(player) >= 2:
        filters.append(LocalCatalogCard.player_name.ilike(f"%{player_name.strip()}%"))
    if number:
        filters.append(LocalCatalogCard.card_number.ilike(f"%{card_number.strip()}%"))
    if filters:
        stmt = stmt.where(or_(*filters) if len(filters) > 1 else filters[0])

    rows = list(
        db.scalars(
            stmt.order_by(
                LocalCatalogCard.card_number.asc(),
                LocalCatalogCard.player_name.asc(),
            ).limit(limit)
        ).all()
    )

    release_name = card_set.release_name or card_set.display_name
    manufacturer = card_set.manufacturer or card_set.brand or "Unknown"
    year_label = card_set.year
    year_int = 0
    if year_label:
        try:
            year_int = int(str(year_label).split("-")[0].split("/")[0])
        except ValueError:
            year_int = 0

    cards: List[CatalogCard] = []
    for row in rows:
        sport = row.sport if isinstance(row.sport, Sport) else Sport.BASKETBALL
        number_raw = (row.card_number or "").strip()
        subset = (row.subset_name or row.subset or "").strip() or None
        cards.append(
            CatalogCard(
                provider="local",
                provider_card_id=row.id,
                sport=sport,
                player_name=row.player_name,
                year=year_int,
                manufacturer=manufacturer,
                set_name=release_name,
                card_number=number_raw or "—",
                team=row.team,
                parallel=(row.parallel_name or row.parallel or None) or None,
                rookie_card=row.rookie_card,
                autograph=row.autograph,
                memorabilia=row.memorabilia,
                image_url=None,
                provider_release_id=card_set.provider_release_id,
                release_name=release_name,
                subset=subset,
                subset_name=subset,
                checklist_entry_id=row.id,
                checklist_group=row.checklist_group,
                year_label=year_label if year_label and "-" in str(year_label) else None,
                card_number_available=bool(number_raw),
                match_source="release",
            )
        )

    budget = api_usage.budget_status(db)
    return {
        "results": cards,
        "count": len(cards),
        "provider": "local",
        "cached": True,
        "external_call_made": False,
        "budget_remaining": budget["local_calls_remaining"],
        "warning": None,
        "release_id": card_set.provider_release_id or "",
        "source": "imported_checklist",
    }


def search_release_cards(
    db: Session,
    *,
    release_id: str,
    player_name: str = "",
    card_number: str = "",
    limit: int = 20,
    client: Optional[CardSightClient] = None,
    manufacturer: Optional[str] = None,
    release_name: Optional[str] = None,
) -> dict:
    """Search cards within one CardSight release. Never downloads the full checklist."""
    limit = min(max(limit, 1), 50)
    player = player_name.strip()
    number = card_number.strip()
    if not _eligible(player, number):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Provide a player name with at least 2 characters "
                "or a non-empty card number"
            ),
        )

    settings = get_settings()
    active = client or CardSightClient()
    budget = api_usage.budget_status(db)

    if not active.configured:
        return {
            "results": [],
            "count": 0,
            "provider": PROVIDER_NAME,
            "cached": False,
            "external_call_made": False,
            "budget_remaining": budget["local_calls_remaining"],
            "warning": "cardsight_not_configured",
            "release_id": release_id,
            "source": "cardsight",
        }

    cache_key = _release_cache_key(release_id, player, number)
    cached = provider_cache.read_cache_json(
        db,
        provider=PROVIDER_NAME,
        operation="release_card_search",
        cache_key=cache_key,
    )
    if cached is not None:
        api_usage.record_usage(
            db,
            provider=PROVIDER_NAME,
            operation="release_card_search",
            success=True,
            counted_against_budget=False,
            cache_hit=True,
            request_fingerprint=cache_key,
        )
        cards = normalize_catalog_results(cached.get("payload"), limit=limit)
        cards = _annotate_release_cards(
            cards,
            release_id=release_id,
            manufacturer=manufacturer,
            release_name=release_name,
        )
        return {
            "results": cards,
            "count": len(cards),
            "provider": PROVIDER_NAME,
            "cached": True,
            "external_call_made": False,
            "budget_remaining": budget["local_calls_remaining"],
            "warning": None,
            "release_id": release_id,
            "source": "provider_cache",
        }

    run = runs.start_run(
        db,
        integration_name="CardSight Release Card Search",
        integration_type="release_card_search",
        direction="inbound",
        source_system="CardSight",
        target_system="CardVault",
        metadata={
            "release_id": release_id,
            "player_name": player or None,
            "card_number": number or None,
            "limit": limit,
        },
        commit=False,
    )

    try:
        api_usage.ensure_budget_available(db)
        payload = active.search_cards(
            release_id=release_id,
            name=player or None,
            number=number or None,
            limit=limit,
        )
        cards = normalize_catalog_results(payload, limit=limit)
        empty = len(cards) == 0
        ttl = (
            timedelta(hours=settings.cardsight_release_card_empty_cache_hours)
            if empty
            else timedelta(days=settings.cardsight_release_card_cache_days)
        )
        provider_cache.write_cache_json(
            db,
            provider=PROVIDER_NAME,
            operation="release_card_search",
            cache_key=cache_key,
            payload={"payload": payload},
            ttl=ttl,
        )
        api_usage.record_usage(
            db,
            provider=PROVIDER_NAME,
            operation="release_card_search",
            success=True,
            counted_against_budget=True,
            cache_hit=False,
            response_status=200,
            request_fingerprint=cache_key,
        )
        cards = _annotate_release_cards(
            cards,
            release_id=release_id,
            manufacturer=manufacturer,
            release_name=release_name,
        )
        runs.update_counts(
            db,
            run,
            received_count=len(cards),
            created_count=len(cards),
            skipped_count=0,
            commit=False,
        )
        runs.complete_run(
            db,
            run,
            metadata={"cached": False, "result_count": len(cards), "empty": empty},
            commit=True,
        )
        remaining = api_usage.budget_status(db)["local_calls_remaining"]
        return {
            "results": cards,
            "count": len(cards),
            "provider": PROVIDER_NAME,
            "cached": False,
            "external_call_made": True,
            "budget_remaining": remaining,
            "warning": None,
            "release_id": release_id,
            "source": "cardsight",
        }
    except CardSightError as exc:
        api_usage.record_usage(
            db,
            provider=PROVIDER_NAME,
            operation="release_card_search",
            success=False,
            counted_against_budget=exc.code
            not in {"cardsight_monthly_budget_reached", "cardsight_not_configured"},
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


def search_card_set_release_cards(
    db: Session,
    card_set: CardSet,
    *,
    player_name: str = "",
    card_number: str = "",
    limit: int = 20,
    client: Optional[CardSightClient] = None,
) -> dict:
    if card_set.catalog_set_id:
        return search_local_checklist_cards(
            db,
            card_set,
            player_name=player_name,
            card_number=card_number,
            limit=limit,
        )
    if not card_set.provider_release_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Card set has no provider_release_id",
        )
    return search_release_cards(
        db,
        release_id=card_set.provider_release_id,
        player_name=player_name,
        card_number=card_number,
        limit=limit,
        client=client,
        manufacturer=card_set.manufacturer or card_set.brand,
        release_name=card_set.release_name or card_set.display_name,
    )


def _annotate_release_cards(
    cards: List[CatalogCard],
    *,
    release_id: str,
    manufacturer: Optional[str],
    release_name: Optional[str],
) -> List[CatalogCard]:
    annotated: List[CatalogCard] = []
    for card in cards:
        data = card.model_dump()
        data["provider_release_id"] = data.get("provider_release_id") or release_id
        data["match_source"] = "release"
        if manufacturer and (
            not data.get("manufacturer")
            or str(data.get("manufacturer")).strip().lower() in {"unknown", ""}
        ):
            data["manufacturer"] = manufacturer
        if release_name:
            data["release_name"] = data.get("release_name") or release_name
            if data.get("set_name") and str(data["set_name"]).lower() in {
                "base set",
                "base",
                "unknown",
            }:
                data["subset"] = data.get("subset") or None
                data["set_name"] = release_name
            elif not data.get("set_name") or data["set_name"] == "Unknown":
                data["set_name"] = release_name
        annotated.append(CatalogCard.model_validate(data))
    return annotated
