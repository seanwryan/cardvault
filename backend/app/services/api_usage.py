"""API usage event recording and monthly budget checks."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.cardsight.exceptions import CardSightQuotaExceeded
from app.models.provider_infra import ApiUsageEvent


def month_start_utc(now: Optional[datetime] = None) -> datetime:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return datetime(current.year, current.month, 1, tzinfo=timezone.utc)


def count_budget_usage(
    db: Session,
    *,
    provider: str = "cardsight",
    since: Optional[datetime] = None,
) -> int:
    start = since or month_start_utc()
    total = db.scalar(
        select(func.count())
        .select_from(ApiUsageEvent)
        .where(
            ApiUsageEvent.provider == provider,
            ApiUsageEvent.counted_against_budget.is_(True),
            ApiUsageEvent.occurred_at >= start,
        )
    )
    return int(total or 0)


def record_usage(
    db: Session,
    *,
    provider: str,
    operation: str,
    success: bool,
    counted_against_budget: bool,
    cache_hit: bool,
    response_status: Optional[int] = None,
    request_fingerprint: Optional[str] = None,
    card_id: Optional[str] = None,
    error_code: Optional[str] = None,
) -> ApiUsageEvent:
    event = ApiUsageEvent(
        provider=provider,
        operation=operation,
        occurred_at=datetime.now(timezone.utc),
        success=success,
        response_status=response_status,
        counted_against_budget=counted_against_budget,
        cache_hit=cache_hit,
        request_fingerprint=request_fingerprint,
        card_id=card_id,
        error_code=error_code,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def ensure_budget_available(db: Session, *, provider: str = "cardsight") -> None:
    """Raise if the local monthly budget has been exhausted."""
    settings = get_settings()
    used = count_budget_usage(db, provider=provider)
    if used >= settings.cardsight_monthly_call_budget:
        raise CardSightQuotaExceeded(
            "CardVault local CardSight monthly call budget has been reached"
        )


def budget_status(db: Session) -> dict:
    settings = get_settings()
    start = month_start_utc()
    used = count_budget_usage(db, provider="cardsight", since=start)
    remaining = max(settings.cardsight_monthly_call_budget - used, 0)
    return {
        "local_monthly_budget": settings.cardsight_monthly_call_budget,
        "local_calls_used": used,
        "local_calls_remaining": remaining,
        "period_start": start,
        "pricing_refresh_hours": settings.cardsight_price_refresh_hours,
    }
