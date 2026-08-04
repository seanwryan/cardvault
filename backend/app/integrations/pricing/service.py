"""Pricing service — provider selection and valuation helpers."""

from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.cardsight.client import CardSightClient
from app.integrations.cardsight.exceptions import CardSightError
from app.integrations.cardsight.pricing import CardSightPricingProvider
from app.integrations.pricing.base import PricingProvider, ValuationRequest, ValuationResult
from app.integrations.pricing.mock import MockPricingProvider

_ERROR_STATUS = {
    "cardsight_not_configured": status.HTTP_400_BAD_REQUEST,
    "cardsight_monthly_budget_reached": status.HTTP_429_TOO_MANY_REQUESTS,
    "cardsight_rate_limited": status.HTTP_429_TOO_MANY_REQUESTS,
    "cardsight_authentication_failed": status.HTTP_502_BAD_GATEWAY,
    "cardsight_unavailable": status.HTTP_503_SERVICE_UNAVAILABLE,
    "cardsight_invalid_response": status.HTTP_502_BAD_GATEWAY,
    "cardsight_bad_request": status.HTTP_400_BAD_REQUEST,
}


def get_pricing_provider(
    provider_name: Optional[str] = None,
    *,
    db: Optional[Session] = None,
    client: Optional[CardSightClient] = None,
) -> PricingProvider:
    """Return the configured pricing provider implementation."""
    settings = get_settings()
    name = (provider_name or settings.pricing_provider).lower()

    if name == "mock":
        return MockPricingProvider()
    if name == "cardsight":
        if db is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="CardSight pricing provider requires a database session",
            )
        return CardSightPricingProvider(db, client=client)

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Unknown pricing provider '{name}'",
    )


def get_valuation(
    *,
    provider: str,
    provider_card_id: str,
    condition: Optional[str] = None,
    grading_company: Optional[str] = None,
    grade: Optional[str] = None,
    force: bool = False,
    db: Optional[Session] = None,
    client: Optional[CardSightClient] = None,
) -> ValuationResult:
    """Look up an estimated market value for a catalog card."""
    if provider.lower() == "local":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                "Card identified in the local catalog, but no pricing source is "
                "configured for local records. Valuation remains unavailable."
            ),
        )

    try:
        pricing = get_pricing_provider(provider, db=db, client=client)
        result = pricing.get_valuation(
            ValuationRequest(
                provider=provider,
                provider_card_id=provider_card_id,
                condition=condition,
                grading_company=grading_company,
                grade=grade,
                force=force,
            )
        )
    except CardSightError as exc:
        raise HTTPException(
            status_code=_ERROR_STATUS.get(exc.code, status.HTTP_503_SERVICE_UNAVAILABLE),
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "valuation_unavailable",
                "message": (
                    "Valuation unavailable for "
                    f"provider '{provider}' card '{provider_card_id}'. "
                    "The card may be identified, but no pricing source matched."
                ),
            },
        )
    return result
