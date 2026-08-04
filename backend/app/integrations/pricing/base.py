"""Pricing provider interfaces."""

from abc import ABC, abstractmethod
from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


class ValuationRequest(BaseModel):
    """Inputs that can refine a market value estimate."""

    provider: str
    provider_card_id: str
    condition: Optional[str] = None
    grading_company: Optional[str] = None
    grade: Optional[str] = None
    force: bool = False


class ValuationResult(BaseModel):
    """Normalized valuation estimate returned to the API layer."""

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


class PricingProvider(ABC):
    """Abstract market valuation provider."""

    name: str

    @abstractmethod
    def get_valuation(self, request: ValuationRequest) -> Optional[ValuationResult]:
        """Return an estimated market value for a catalog card, if available."""
