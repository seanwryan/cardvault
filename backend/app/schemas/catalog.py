"""API schemas for catalog search and valuation responses."""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field

from app.integrations.card_catalog.base import CatalogCard, PriceEstimateTier
from app.models.card import Sport


class CatalogCardResponse(BaseModel):
    """Normalized catalog card exposed by the API."""

    provider: str
    provider_card_id: str
    sport: Sport
    player_name: str
    year: int
    manufacturer: str
    set_name: str
    card_number: str
    team: Optional[str] = None
    parallel: Optional[str] = None
    rookie_card: bool = False
    autograph: bool = False
    memorabilia: bool = False
    image_url: Optional[str] = None
    available_price_estimates: Optional[PriceEstimateTier] = None
    provider_release_id: Optional[str] = None
    release_name: Optional[str] = None
    subset: Optional[str] = None
    year_label: Optional[str] = None
    card_number_available: bool = True
    match_source: Optional[str] = None
    checklist_entry_id: Optional[str] = None
    checklist_group: Optional[str] = None
    subset_name: Optional[str] = None

    @classmethod
    def from_catalog(cls, card: CatalogCard) -> "CatalogCardResponse":
        return cls.model_validate(card.model_dump())


class CatalogSearchResponse(BaseModel):
    """Search results payload."""

    query: str
    results: List[CatalogCardResponse]
    count: int
    provider: Optional[str] = None
    fallback_used: bool = False
    warning: Optional[str] = None


class ValuationResponse(BaseModel):
    """Estimated market value response."""

    estimated_value: Optional[Decimal] = Field(default=None, ge=0)
    currency: str = "USD"
    valuation_type: str
    source: str
    source_card_id: str
    condition: Optional[str] = None
    grading_company: Optional[str] = None
    grade: Optional[str] = None
    retrieved_at: datetime
    confidence: str
    explanation: str
    low: Optional[Decimal] = None
    high: Optional[Decimal] = None
    average: Optional[Decimal] = None
    median: Optional[Decimal] = None
    sample_size: Optional[int] = None
    last_sale_price: Optional[Decimal] = None
    last_sale_date: Optional[str] = None
    raw_count: Optional[int] = None
    graded_count: Optional[int] = None
    cache_hit: bool = False
    message: Optional[str] = None


class CardSightStatusResponse(BaseModel):
    """Local CardSight integration status (not official provider quota)."""

    configured: bool
    available: bool
    provider: str = "cardsight"
    local_monthly_budget: int
    local_calls_used: int
    local_calls_remaining: int
    period_start: datetime
    pricing_refresh_hours: int
    last_error: Optional[str] = None


class ValuationRefreshResponse(BaseModel):
    """Result of refreshing valuation for an inventory card."""

    card_id: str
    valuation: ValuationResponse
    applied_to_card: bool = False
    manual_value_preserved: bool = False
    cache_hit: bool = False
