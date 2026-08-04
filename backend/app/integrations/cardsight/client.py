"""HTTP client for the CardSight REST API."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import httpx

from app.core.config import Settings, get_settings
from app.integrations.cardsight.exceptions import (
    CardSightAuthenticationError,
    CardSightBadRequest,
    CardSightBadResponse,
    CardSightNotConfigured,
    CardSightQuotaExceeded,
    CardSightRateLimited,
    CardSightUnavailable,
)

logger = logging.getLogger(__name__)


class CardSightClient:
    """Thin httpx wrapper. Never logs API keys or Authorization headers."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    @property
    def configured(self) -> bool:
        return bool(self.settings.cardsight_api_key and self.settings.cardsight_api_key.strip())

    def _headers(self) -> Dict[str, str]:
        if not self.configured:
            raise CardSightNotConfigured("CardSight API key is not configured")
        return {
            "X-API-Key": self.settings.cardsight_api_key.strip(),
            "Accept": "application/json",
        }

    def _map_status(self, response: httpx.Response) -> None:
        status = response.status_code
        if status < 400:
            return
        # Never include response headers (may echo auth) in errors.
        if status in (401, 403):
            raise CardSightAuthenticationError(
                "CardSight authentication failed",
                status_code=status,
            )
        if status == 429:
            # Distinguish quota vs rate limit when body hints quota; default rate limit.
            body = (response.text or "").lower()
            if "quota" in body or "monthly" in body:
                raise CardSightQuotaExceeded(
                    "CardSight quota exceeded",
                    status_code=status,
                )
            raise CardSightRateLimited(
                "CardSight rate limit exceeded",
                status_code=status,
            )
        if status == 400:
            raise CardSightBadRequest(
                "CardSight rejected the request",
                status_code=status,
            )
        if 500 <= status <= 599:
            raise CardSightUnavailable(
                "CardSight is temporarily unavailable",
                status_code=status,
            )
        raise CardSightUnavailable(
            f"CardSight request failed with status {status}",
            status_code=status,
        )

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """Perform a CardSight HTTP call and return parsed JSON."""
        url = f"{self.settings.cardsight_base_url.rstrip('/')}/{path.lstrip('/')}"
        try:
            with httpx.Client(
                timeout=self.settings.cardsight_timeout_seconds,
            ) as client:
                response = client.request(
                    method,
                    url,
                    headers=self._headers(),
                    params=params,
                    json=json_body,
                )
        except httpx.TimeoutException as exc:
            logger.warning("CardSight timeout for %s %s", method, path)
            raise CardSightUnavailable("CardSight request timed out") from exc
        except httpx.HTTPError as exc:
            logger.warning("CardSight network error for %s %s", method, path)
            raise CardSightUnavailable("CardSight network error") from exc

        self._map_status(response)

        if not response.content:
            return None
        try:
            return response.json()
        except ValueError as exc:
            raise CardSightBadResponse("CardSight returned invalid JSON") from exc

    def search_catalog(self, query: str, *, limit: int = 20) -> Any:
        return self.request(
            "GET",
            "/v1/catalog/search",
            params={"q": query, "limit": limit},
        )

    def search_releases(self, query: str, *, limit: int = 20) -> Any:
        """Search CardSight releases (preferred for set-backed collections)."""
        return self.request(
            "GET",
            "/v1/catalog/releases",
            params={"q": query, "take": limit, "limit": limit},
        )

    def search_sets(self, query: str, *, limit: int = 20) -> Any:
        return self.request(
            "GET",
            "/v1/catalog/sets",
            params={"q": query, "take": limit, "limit": limit},
        )

    def get_release(self, release_id: str) -> Any:
        """Fetch detailed metadata for one release."""
        return self.request("GET", f"/v1/catalog/releases/{release_id}")

    def list_release_cards(
        self,
        release_id: str,
        *,
        name: Optional[str] = None,
        limit: int = 20,
    ) -> Any:
        """List/search cards inside a release (checklist-scoped)."""
        params: Dict[str, Any] = {"take": limit, "limit": limit}
        if name and name.strip():
            params["name"] = name.strip()
        return self.request(
            "GET",
            f"/v1/catalog/releases/{release_id}/cards",
            params=params,
        )

    def search_cards(
        self,
        *,
        release_id: Optional[str] = None,
        name: Optional[str] = None,
        number: Optional[str] = None,
        query: Optional[str] = None,
        limit: int = 20,
    ) -> Any:
        """Search catalog cards with optional release-scoped filters."""
        params: Dict[str, Any] = {"take": limit, "limit": limit}
        if release_id:
            params["releaseId"] = release_id
        if name and name.strip():
            params["name"] = name.strip()
        if number and number.strip():
            params["number"] = number.strip()
        if query and query.strip():
            params["q"] = query.strip()
        return self.request("GET", "/v1/catalog/cards", params=params)

    def list_manufacturers(self, *, limit: int = 100, skip: int = 0) -> Any:
        return self.request(
            "GET",
            "/v1/catalog/manufacturers",
            params={"take": limit, "limit": limit, "skip": skip},
        )

    def list_segments(self, *, limit: int = 100, skip: int = 0) -> Any:
        return self.request(
            "GET",
            "/v1/catalog/segments",
            params={"take": limit, "limit": limit, "skip": skip},
        )

    def get_catalog_card(self, card_id: str) -> Any:
        return self.request("GET", f"/v1/catalog/cards/{card_id}")

    def get_pricing(self, card_id: str) -> Any:
        return self.request("GET", f"/v1/pricing/{card_id}")

    def health_auth(self) -> Any:
        return self.request("GET", "/health/auth")
