"""Typed exceptions for CardSight integration failures."""

from typing import Optional


class CardSightError(Exception):
    """Base CardSight integration error."""

    code: str = "cardsight_error"

    def __init__(self, message: str, *, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class CardSightNotConfigured(CardSightError):
    code = "cardsight_not_configured"


class CardSightAuthenticationError(CardSightError):
    code = "cardsight_authentication_failed"


class CardSightQuotaExceeded(CardSightError):
    code = "cardsight_monthly_budget_reached"


class CardSightRateLimited(CardSightError):
    code = "cardsight_rate_limited"


class CardSightUnavailable(CardSightError):
    code = "cardsight_unavailable"


class CardSightBadResponse(CardSightError):
    code = "cardsight_invalid_response"


class CardSightBadRequest(CardSightError):
    code = "cardsight_bad_request"
