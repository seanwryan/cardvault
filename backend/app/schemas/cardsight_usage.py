"""Schemas for CardSight usage dashboard."""

from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class CardSightRecentCall(BaseModel):
    operation: str
    bucket: str
    occurred_at: datetime
    success: bool
    cache_hit: bool
    counted_against_budget: bool
    error_code: Optional[str] = None
    request_fingerprint: Optional[str] = None
    api_calls: int = 0
    activity_label: str


class CardSightUsageBreakdown(BaseModel):
    cache_hits: int = 0
    external_searches: int = 0
    metadata_refreshes: int = 0
    checklist_imports: int = 0
    pricing_refreshes: int = 0


class CardSightUsageResponse(BaseModel):
    """Safe CardSight usage dashboard payload (never includes API keys)."""

    provider: str = "cardsight"
    configured: bool
    monthly_budget: int
    calls_used: int
    calls_remaining: int
    period_start: datetime
    reset_at: datetime
    reset_period: str
    cache_hits: int
    outbound_calls: Dict[str, int] = Field(default_factory=dict)
    breakdown: CardSightUsageBreakdown = Field(default_factory=CardSightUsageBreakdown)
    recent_calls: List[CardSightRecentCall] = Field(default_factory=list)
    status: str
