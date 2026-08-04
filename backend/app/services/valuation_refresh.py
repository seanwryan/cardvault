"""Refresh inventory card valuations from external providers."""

from __future__ import annotations

import json
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.integrations.pricing import service as pricing_service
from app.models.provider_infra import CardValuationHistory
from app.schemas.catalog import ValuationRefreshResponse, ValuationResponse
from app.services.cards import get_card


def refresh_card_valuation(
    db: Session,
    card_id: str,
    *,
    force: bool = False,
) -> ValuationRefreshResponse:
    """Fetch provider valuation for a saved card without silently overwriting manuals."""
    card = get_card(db, card_id)
    if card.catalog_provider != "cardsight" or not card.catalog_card_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "card_not_linked_to_cardsight",
                "message": (
                    "This card is not linked to a CardSight catalog record. "
                    "Refresh is only available for cardsight-sourced cards."
                ),
            },
        )

    result = pricing_service.get_valuation(
        provider="cardsight",
        provider_card_id=card.catalog_card_id,
        condition=card.condition,
        grading_company=card.grading_company,
        grade=card.grade,
        force=force,
        db=db,
    )

    valuation = ValuationResponse.model_validate(result.model_dump())
    history = CardValuationHistory(
        card_id=card.id,
        provider="cardsight",
        estimated_value=str(result.estimated_value) if result.estimated_value is not None else None,
        currency=result.currency,
        checked_at=result.retrieved_at,
        confidence=result.confidence,
        metadata_json=json.dumps(
            {
                "valuation_type": result.valuation_type,
                "sample_size": result.sample_size,
                "cache_hit": result.cache_hit,
                "message": result.message,
            },
            default=str,
        ),
    )
    db.add(history)

    applied = False
    manual_preserved = False
    if card.valuation_is_manual:
        manual_preserved = True
    elif result.estimated_value is not None:
        card.estimated_value = result.estimated_value
        card.valuation_source = "cardsight"
        card.valuation_updated_at = result.retrieved_at
        card.valuation_confidence = result.confidence
        card.valuation_is_manual = False
        db.add(card)
        applied = True

    db.commit()

    return ValuationRefreshResponse(
        card_id=card.id,
        valuation=valuation,
        applied_to_card=applied,
        manual_value_preserved=manual_preserved,
        cache_hit=result.cache_hit,
    )


def cardsight_status(db: Session) -> dict:
    from app.integrations.cardsight.client import CardSightClient
    from app.services import api_usage

    client = CardSightClient()
    budget = api_usage.budget_status(db)
    last_error = None
    # Surface most recent failed cardsight event this month, if any.
    from sqlalchemy import select

    from app.models.provider_infra import ApiUsageEvent

    failed = db.scalars(
        select(ApiUsageEvent)
        .where(
            ApiUsageEvent.provider == "cardsight",
            ApiUsageEvent.success.is_(False),
            ApiUsageEvent.occurred_at >= budget["period_start"],
        )
        .order_by(ApiUsageEvent.occurred_at.desc())
    ).first()
    if failed is not None:
        last_error = failed.error_code

    available = client.configured and budget["local_calls_remaining"] > 0
    return {
        "configured": client.configured,
        "available": available,
        "provider": "cardsight",
        **budget,
        "last_error": last_error,
    }
