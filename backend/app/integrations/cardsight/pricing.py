"""CardSight pricing provider with caching and derived median estimates."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.cardsight.client import CardSightClient
from app.integrations.cardsight.exceptions import (
    CardSightError,
    CardSightNotConfigured,
    CardSightQuotaExceeded,
)
from app.integrations.cardsight.normalize import (
    confidence_for_sample,
    dig,
    extract_object,
    extract_sale_prices,
    median,
)
from app.integrations.pricing.base import PricingProvider, ValuationRequest, ValuationResult
from app.services import api_usage, provider_cache

PROVIDER_NAME = "cardsight"


def _as_decimal(value: Any) -> Optional[Decimal]:
    if value is None or value == "":
        return None
    try:
        amount = Decimal(str(value))
    except Exception:  # noqa: BLE001
        return None
    if amount <= 0:
        return None
    return amount


def build_valuation_from_payload(
    payload: Any,
    *,
    card_id: str,
    condition: Optional[str],
    grading_company: Optional[str],
    grade: Optional[str],
    cache_hit: bool = False,
) -> ValuationResult:
    """Normalize pricing payload into a valuation result without inventing prices."""
    obj = extract_object(payload)
    now = datetime.now(timezone.utc)

    direct = _as_decimal(
        dig(
            obj,
            "estimated_value",
            "estimate",
            "market_value",
            "marketValue",
            "summary.value",
            "summary.average",
            "average",
            "avg",
            "price",
        )
    )
    low = _as_decimal(dig(obj, "low", "min", "summary.low"))
    high = _as_decimal(dig(obj, "high", "max", "summary.high"))
    average = _as_decimal(dig(obj, "average", "avg", "summary.average"))
    median_value = _as_decimal(dig(obj, "median", "summary.median"))
    sample_size = dig(obj, "sample_size", "sampleSize", "count", "summary.count")
    try:
        sample_size_int = int(sample_size) if sample_size is not None else None
    except (TypeError, ValueError):
        sample_size_int = None

    currency = str(dig(obj, "currency", "summary.currency") or "USD")
    last_sale_price = _as_decimal(
        dig(obj, "last_sale_price", "lastSalePrice", "last_sale.price", "lastSale.price")
    )
    last_sale_date = dig(
        obj, "last_sale_date", "lastSaleDate", "last_sale.date", "lastSale.date"
    )
    if last_sale_date is not None:
        last_sale_date = str(last_sale_date)

    prefer_raw = not (grading_company or grade)
    sales = extract_sale_prices(payload, prefer_raw=prefer_raw)
    raw_sales = extract_sale_prices(payload, prefer_raw=True)
    graded_sales = extract_sale_prices(payload, prefer_raw=False)

    derived_median = median(sales)
    if direct is None and derived_median is not None:
        direct = derived_median
        median_value = derived_median
        sample_size_int = len(sales)
        valuation_type = "derived_median_estimate"
        explanation = (
            "Estimated from CardSight completed-sale listings using a median of "
            f"{len(sales)} comparable sales. Not a guaranteed market value."
        )
        confidence = confidence_for_sample(len(sales))
    elif direct is not None:
        valuation_type = "provider_summary"
        explanation = (
            "CardSight provided a summary market estimate. "
            "Treat as an estimate only."
        )
        confidence = "medium" if sample_size_int is None else confidence_for_sample(sample_size_int)
    else:
        valuation_type = "unavailable"
        explanation = (
            "CardSight returned pricing data, but no trustworthy estimate could be "
            "computed from comparable completed sales."
        )
        confidence = "none"

    if low is None and sales:
        low = min(sales)
    if high is None and sales:
        high = max(sales)
    if average is None and sales:
        average = (sum(sales) / Decimal(len(sales))).quantize(Decimal("0.01"))
    if median_value is None and derived_median is not None:
        median_value = derived_median

    message = None
    if direct is None:
        message = "valuation_unavailable"

    return ValuationResult(
        estimated_value=direct,
        currency=currency,
        valuation_type=valuation_type,
        source=PROVIDER_NAME,
        source_card_id=card_id,
        condition=condition,
        grading_company=grading_company,
        grade=grade,
        retrieved_at=now,
        confidence=confidence,
        explanation=explanation,
        low=low,
        high=high,
        average=average,
        median=median_value,
        sample_size=sample_size_int if sample_size_int is not None else (len(sales) or None),
        last_sale_price=last_sale_price,
        last_sale_date=last_sale_date,
        raw_count=len(raw_sales) or None,
        graded_count=len(graded_sales) or None,
        cache_hit=cache_hit,
        message=message,
    )


class CardSightPricingProvider(PricingProvider):
    """External CardSight pricing lookups."""

    name = PROVIDER_NAME

    def __init__(
        self,
        db: Session,
        *,
        client: Optional[CardSightClient] = None,
    ) -> None:
        self._db = db
        self._client = client or CardSightClient()
        self._settings = get_settings()
        self.last_error: Optional[str] = None

    def get_valuation(self, request: ValuationRequest) -> Optional[ValuationResult]:
        self.last_error = None
        if not self._client.configured:
            self.last_error = CardSightNotConfigured.code
            raise CardSightNotConfigured("CardSight API key is not configured")

        cache_key = provider_cache.fingerprint(
            "price",
            request.provider_card_id,
            request.condition,
            request.grading_company,
            request.grade,
        )
        if not request.force:
            cached = provider_cache.read_cache_json(
                self._db,
                provider=PROVIDER_NAME,
                operation="pricing",
                cache_key=cache_key,
            )
            if cached is not None:
                api_usage.record_usage(
                    self._db,
                    provider=PROVIDER_NAME,
                    operation="pricing",
                    success=True,
                    counted_against_budget=False,
                    cache_hit=True,
                    request_fingerprint=cache_key,
                    card_id=request.provider_card_id,
                )
                result = build_valuation_from_payload(
                    cached,
                    card_id=request.provider_card_id,
                    condition=request.condition,
                    grading_company=request.grading_company,
                    grade=request.grade,
                    cache_hit=True,
                )
                return result

        try:
            api_usage.ensure_budget_available(self._db)
            payload = self._client.get_pricing(request.provider_card_id)
            provider_cache.write_cache_json(
                self._db,
                provider=PROVIDER_NAME,
                operation="pricing",
                cache_key=cache_key,
                payload=payload,
                ttl=timedelta(hours=self._settings.cardsight_price_refresh_hours),
            )
            api_usage.record_usage(
                self._db,
                provider=PROVIDER_NAME,
                operation="pricing",
                success=True,
                counted_against_budget=True,
                cache_hit=False,
                response_status=200,
                request_fingerprint=cache_key,
                card_id=request.provider_card_id,
            )
            return build_valuation_from_payload(
                payload,
                card_id=request.provider_card_id,
                condition=request.condition,
                grading_company=request.grading_company,
                grade=request.grade,
                cache_hit=False,
            )
        except CardSightQuotaExceeded as exc:
            self.last_error = exc.code
            api_usage.record_usage(
                self._db,
                provider=PROVIDER_NAME,
                operation="pricing",
                success=False,
                counted_against_budget=False,
                cache_hit=False,
                request_fingerprint=cache_key,
                card_id=request.provider_card_id,
                error_code=exc.code,
            )
            raise
        except CardSightError as exc:
            self.last_error = exc.code
            api_usage.record_usage(
                self._db,
                provider=PROVIDER_NAME,
                operation="pricing",
                success=False,
                counted_against_budget=True,
                cache_hit=False,
                response_status=exc.status_code,
                request_fingerprint=cache_key,
                card_id=request.provider_card_id,
                error_code=exc.code,
            )
            raise
