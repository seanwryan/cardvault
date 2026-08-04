"""Deterministic mock pricing provider for development and tests."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from app.integrations.card_catalog.mock import MOCK_CATALOG, PROVIDER_NAME
from app.integrations.pricing.base import PricingProvider, ValuationRequest, ValuationResult


def _normalize(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class MockPricingProvider(PricingProvider):
    """Estimate values from seeded catalog tiers.

    Values are illustrative estimates only — not live market quotes.
    """

    name = PROVIDER_NAME

    def get_valuation(self, request: ValuationRequest) -> Optional[ValuationResult]:
        if request.provider != PROVIDER_NAME:
            return None

        card = MOCK_CATALOG.get(request.provider_card_id)
        if card is None or card.available_price_estimates is None:
            return None

        tiers = card.available_price_estimates
        condition = _normalize(request.condition)
        grading_company = _normalize(request.grading_company)
        grade = _normalize(request.grade)

        estimated: Optional[Decimal] = None
        valuation_type = "ungraded_estimate"
        confidence = "medium"
        explanation = (
            "Mock ungraded estimate derived from seeded catalog tiers for development."
        )

        company = (grading_company or "").lower()
        grade_value = (grade or "").strip()

        if company in {"psa", "professional sports authenticator"} and grade_value:
            if grade_value in {"10", "10.0", "GEM MT 10"}:
                estimated = tiers.psa_10
                valuation_type = "graded_estimate"
                confidence = "high"
                explanation = (
                    "Mock PSA 10 graded estimate from seeded catalog tiers. "
                    "Not a live market quote."
                )
            elif grade_value in {"9", "9.0", "MINT 9"}:
                estimated = tiers.psa_9
                valuation_type = "graded_estimate"
                confidence = "high"
                explanation = (
                    "Mock PSA 9 graded estimate from seeded catalog tiers. "
                    "Not a live market quote."
                )
            elif grade_value in {"8", "8.0", "NM-MT 8"}:
                estimated = tiers.psa_8
                valuation_type = "graded_estimate"
                confidence = "medium"
                explanation = (
                    "Mock PSA 8 graded estimate from seeded catalog tiers. "
                    "Not a live market quote."
                )
            else:
                estimated = tiers.ungraded
                valuation_type = "fallback_estimate"
                confidence = "low"
                explanation = (
                    f"Unrecognized PSA grade '{grade_value}'. "
                    "Fell back to the mock ungraded estimate."
                )
        elif grading_company and grade:
            # Non-PSA graded inputs use a conservative midpoint between ungraded and PSA 8.
            base = tiers.ungraded or Decimal("0")
            psa8 = tiers.psa_8 or base
            estimated = ((base + psa8) / Decimal("2")).quantize(Decimal("0.01"))
            valuation_type = "graded_estimate"
            confidence = "low"
            explanation = (
                f"Mock estimate for {grading_company} {grade}. "
                "Derived from seeded tiers; not a live market quote."
            )
        else:
            estimated = tiers.ungraded
            if condition:
                lowered = condition.lower()
                if "mint" in lowered and "near" not in lowered:
                    estimated = (estimated * Decimal("1.15")).quantize(Decimal("0.01"))
                    explanation = (
                        "Mock ungraded estimate adjusted upward for mint condition. "
                        "Not a live market quote."
                    )
                elif "poor" in lowered or "damaged" in lowered:
                    estimated = (estimated * Decimal("0.55")).quantize(Decimal("0.01"))
                    explanation = (
                        "Mock ungraded estimate adjusted downward for lower condition. "
                        "Not a live market quote."
                    )

        if estimated is None:
            return None

        return ValuationResult(
            estimated_value=estimated,
            currency="USD",
            valuation_type=valuation_type,
            source=PROVIDER_NAME,
            source_card_id=request.provider_card_id,
            condition=condition,
            grading_company=grading_company,
            grade=grade,
            retrieved_at=datetime(2026, 7, 28, 12, 0, 0, tzinfo=timezone.utc),
            confidence=confidence,
            explanation=explanation,
        )
