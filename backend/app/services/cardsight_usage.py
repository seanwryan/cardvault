"""CardSight usage dashboard aggregation (no secrets)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.provider_infra import ApiUsageEvent
from app.services import api_usage

PROVIDER = "cardsight"

# Map raw operation names into dashboard buckets.
OPERATION_BUCKETS = {
    "set_search": "external_search",
    "catalog_search": "external_search",
    "catalog_card": "external_search",
    "release_card_search": "external_search",
    "release_detail": "metadata_refresh",
    "manufacturers_list": "metadata_refresh",
    "segments_list": "metadata_refresh",
    "set_enrichment": "metadata_refresh",
    "checklist_import": "checklist_import",
    "checklist_browse": "checklist_browse",
    "pricing": "pricing",
    "catalog_pricing": "pricing",
    "price_refresh": "pricing",
}

EXTERNAL_SEARCH_OPS = {
    "set_search",
    "catalog_search",
    "catalog_card",
    "release_card_search",
}
METADATA_OPS = {
    "release_detail",
    "manufacturers_list",
    "segments_list",
    "set_enrichment",
}
CHECKLIST_IMPORT_OPS = {"checklist_import"}
PRICING_OPS = {"pricing", "catalog_pricing", "price_refresh"}


def usage_status(remaining: int) -> str:
    if remaining <= 0:
        return "exhausted"
    if remaining <= 25:
        return "critical"
    if remaining <= 100:
        return "low"
    return "normal"


def period_reset_at(period_start: datetime) -> datetime:
    """First instant of the next UTC month after period_start."""
    year = period_start.year
    month = period_start.month
    if month == 12:
        return datetime(year + 1, 1, 1, tzinfo=timezone.utc)
    return datetime(year, month + 1, 1, tzinfo=timezone.utc)


def _bucket(operation: str) -> str:
    return OPERATION_BUCKETS.get(operation, operation)


def activity_label_for_event(
    *,
    operation: str,
    cache_hit: bool,
    counted_against_budget: bool,
) -> tuple[str, int]:
    """Return (display label, api_calls consumed) for a usage event."""
    api_calls = 1 if counted_against_budget else 0
    bucket = _bucket(operation)

    if cache_hit or (bucket == "external_search" and not counted_against_budget):
        return "✓ Local search (0 API calls)", 0

    if bucket == "checklist_browse":
        return "Browse checklist (0 API calls)", 0

    if bucket == "checklist_import":
        # Prefer the product framing: file/local checklist imports are free.
        # Online CardSight imports that consumed budget still report the true cost.
        if api_calls:
            return f"Import checklist ({api_calls} API call{'s' if api_calls != 1 else ''})", api_calls
        return "Import checklist (0 API calls)", 0

    if bucket == "metadata_refresh":
        if api_calls:
            return f"Refresh metadata ({api_calls} API call{'s' if api_calls != 1 else ''})", api_calls
        return "Refresh metadata (0 API calls)", 0

    if bucket == "external_search":
        if api_calls:
            return f"Search CardSight ({api_calls} API call{'s' if api_calls != 1 else ''})", api_calls
        return "✓ Local search (0 API calls)", 0

    if bucket == "pricing":
        if api_calls:
            return f"Refresh pricing ({api_calls} API call{'s' if api_calls != 1 else ''})", api_calls
        return "Cached pricing (0 API calls)", 0

    if api_calls:
        return f"{operation.replace('_', ' ').title()} ({api_calls} API call{'s' if api_calls != 1 else ''})", api_calls
    return f"{operation.replace('_', ' ').title()} (0 API calls)", 0


def cardsight_usage(db: Session, *, recent_limit: int = 50) -> Dict[str, Any]:
    """Build a safe usage payload for the Integrations dashboard."""
    settings = get_settings()
    budget = api_usage.budget_status(db)
    period_start = budget["period_start"]
    remaining = int(budget["local_calls_remaining"])
    used = int(budget["local_calls_used"])
    monthly = int(budget["local_monthly_budget"])

    cache_hits = int(
        db.scalar(
            select(func.count())
            .select_from(ApiUsageEvent)
            .where(
                ApiUsageEvent.provider == PROVIDER,
                ApiUsageEvent.cache_hit.is_(True),
                ApiUsageEvent.occurred_at >= period_start,
            )
        )
        or 0
    )

    outbound_rows = db.execute(
        select(
            ApiUsageEvent.operation,
            func.count().label("count"),
        )
        .where(
            ApiUsageEvent.provider == PROVIDER,
            ApiUsageEvent.counted_against_budget.is_(True),
            ApiUsageEvent.occurred_at >= period_start,
        )
        .group_by(ApiUsageEvent.operation)
    ).all()

    outbound_by_operation: Dict[str, int] = {
        "set_search": 0,
        "set_enrichment": 0,
        "release_card_search": 0,
        "pricing": 0,
        "checklist_import": 0,
    }
    external_searches = 0
    metadata_refreshes = 0
    pricing_refreshes = 0
    for operation, count in outbound_rows:
        op = str(operation)
        count_i = int(count)
        bucket = _bucket(op)
        # Preserve legacy keys used by Integrations page.
        if op in outbound_by_operation:
            outbound_by_operation[op] = outbound_by_operation.get(op, 0) + count_i
        elif bucket == "metadata_refresh":
            outbound_by_operation["set_enrichment"] = (
                outbound_by_operation.get("set_enrichment", 0) + count_i
            )
        elif bucket == "pricing":
            outbound_by_operation["pricing"] = outbound_by_operation.get("pricing", 0) + count_i
        elif bucket == "external_search":
            if op == "release_card_search":
                outbound_by_operation["release_card_search"] = (
                    outbound_by_operation.get("release_card_search", 0) + count_i
                )
            else:
                outbound_by_operation["set_search"] = (
                    outbound_by_operation.get("set_search", 0) + count_i
                )
        elif bucket == "checklist_import":
            outbound_by_operation["checklist_import"] = (
                outbound_by_operation.get("checklist_import", 0) + count_i
            )

        if op in EXTERNAL_SEARCH_OPS:
            external_searches += count_i
        elif op in METADATA_OPS:
            metadata_refreshes += count_i
        elif op in PRICING_OPS:
            pricing_refreshes += count_i

    checklist_imports = int(
        db.scalar(
            select(func.count())
            .select_from(ApiUsageEvent)
            .where(
                ApiUsageEvent.provider == PROVIDER,
                ApiUsageEvent.operation.in_(tuple(CHECKLIST_IMPORT_OPS)),
                ApiUsageEvent.occurred_at >= period_start,
            )
        )
        or 0
    )

    recent_events = list(
        db.scalars(
            select(ApiUsageEvent)
            .where(
                ApiUsageEvent.provider == PROVIDER,
                ApiUsageEvent.occurred_at >= period_start,
            )
            .order_by(ApiUsageEvent.occurred_at.desc())
            .limit(recent_limit)
        ).all()
    )

    recent_calls: List[Dict[str, Any]] = []
    for event in recent_events:
        label, api_calls = activity_label_for_event(
            operation=event.operation,
            cache_hit=event.cache_hit,
            counted_against_budget=event.counted_against_budget,
        )
        recent_calls.append(
            {
                "operation": event.operation,
                "bucket": _bucket(event.operation),
                "occurred_at": event.occurred_at,
                "success": event.success,
                "cache_hit": event.cache_hit,
                "counted_against_budget": event.counted_against_budget,
                "error_code": event.error_code,
                # Never include fingerprints that might echo secrets; truncate only.
                "request_fingerprint": (event.request_fingerprint or "")[:12] or None,
                "api_calls": api_calls,
                "activity_label": label,
            }
        )

    configured = bool(settings.cardsight_api_key and settings.cardsight_api_key.strip())

    return {
        "provider": PROVIDER,
        "configured": configured,
        "monthly_budget": monthly,
        "calls_used": used,
        "calls_remaining": remaining,
        "period_start": period_start,
        "reset_at": period_reset_at(period_start),
        "reset_period": period_start.strftime("%Y-%m"),
        "cache_hits": cache_hits,
        "outbound_calls": outbound_by_operation,
        "breakdown": {
            "cache_hits": cache_hits,
            "external_searches": external_searches,
            "metadata_refreshes": metadata_refreshes,
            "checklist_imports": checklist_imports,
            "pricing_refreshes": pricing_refreshes,
        },
        "recent_calls": recent_calls,
        "status": usage_status(remaining),
        # Explicitly absent: api_key, base_url credentials, headers
    }
