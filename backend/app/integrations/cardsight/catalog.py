"""CardSight catalog provider with caching and local budget enforcement."""

from __future__ import annotations

from datetime import timedelta
from typing import List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.card_catalog.base import CardCatalogProvider, CatalogCard
from app.integrations.cardsight.client import CardSightClient
from app.integrations.cardsight.exceptions import (
    CardSightError,
    CardSightNotConfigured,
    CardSightQuotaExceeded,
)
from app.integrations.cardsight.normalize import normalize_catalog_card, normalize_catalog_results
from app.services import api_usage, provider_cache

PROVIDER_NAME = "cardsight"


class CardSightCatalogProvider(CardCatalogProvider):
    """External CardSight catalog search and lookup."""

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

    @property
    def configured(self) -> bool:
        return self._client.configured

    def search(self, query: str, *, limit: int = 20) -> List[CatalogCard]:
        self.last_error = None
        if not self.configured:
            self.last_error = CardSightNotConfigured.code
            return []

        normalized = provider_cache.normalize_query(query)
        cache_key = provider_cache.fingerprint("search", normalized, limit)
        cached = provider_cache.read_cache_json(
            self._db,
            provider=PROVIDER_NAME,
            operation="catalog_search",
            cache_key=cache_key,
        )
        if cached is not None:
            api_usage.record_usage(
                self._db,
                provider=PROVIDER_NAME,
                operation="catalog_search",
                success=True,
                counted_against_budget=False,
                cache_hit=True,
                request_fingerprint=cache_key,
            )
            return normalize_catalog_results(cached, limit=limit)

        try:
            api_usage.ensure_budget_available(self._db)
            payload = self._client.search_catalog(query, limit=limit)
            provider_cache.write_cache_json(
                self._db,
                provider=PROVIDER_NAME,
                operation="catalog_search",
                cache_key=cache_key,
                payload=payload,
                ttl=timedelta(hours=self._settings.cardsight_search_cache_hours),
            )
            api_usage.record_usage(
                self._db,
                provider=PROVIDER_NAME,
                operation="catalog_search",
                success=True,
                counted_against_budget=True,
                cache_hit=False,
                response_status=200,
                request_fingerprint=cache_key,
            )
            return normalize_catalog_results(payload, limit=limit)
        except CardSightQuotaExceeded as exc:
            # Local budget check rejected the call before any outbound request.
            self.last_error = exc.code
            api_usage.record_usage(
                self._db,
                provider=PROVIDER_NAME,
                operation="catalog_search",
                success=False,
                counted_against_budget=False,
                cache_hit=False,
                request_fingerprint=cache_key,
                error_code=exc.code,
            )
            return []
        except CardSightError as exc:
            self.last_error = exc.code
            api_usage.record_usage(
                self._db,
                provider=PROVIDER_NAME,
                operation="catalog_search",
                success=False,
                counted_against_budget=True,
                cache_hit=False,
                response_status=exc.status_code,
                request_fingerprint=cache_key,
                error_code=exc.code,
            )
            return []

    def get_card(self, provider_card_id: str) -> Optional[CatalogCard]:
        self.last_error = None
        if not self.configured:
            self.last_error = CardSightNotConfigured.code
            return None

        cache_key = provider_cache.fingerprint("card", provider_card_id)
        cached = provider_cache.read_cache_json(
            self._db,
            provider=PROVIDER_NAME,
            operation="catalog_card",
            cache_key=cache_key,
        )
        if cached is not None:
            api_usage.record_usage(
                self._db,
                provider=PROVIDER_NAME,
                operation="catalog_card",
                success=True,
                counted_against_budget=False,
                cache_hit=True,
                request_fingerprint=cache_key,
                card_id=provider_card_id,
            )
            return normalize_catalog_card(cached)

        try:
            api_usage.ensure_budget_available(self._db)
            payload = self._client.get_catalog_card(provider_card_id)
            provider_cache.write_cache_json(
                self._db,
                provider=PROVIDER_NAME,
                operation="catalog_card",
                cache_key=cache_key,
                payload=payload,
                ttl=timedelta(days=self._settings.cardsight_card_cache_days),
            )
            api_usage.record_usage(
                self._db,
                provider=PROVIDER_NAME,
                operation="catalog_card",
                success=True,
                counted_against_budget=True,
                cache_hit=False,
                response_status=200,
                request_fingerprint=cache_key,
                card_id=provider_card_id,
            )
            return normalize_catalog_card(payload)
        except CardSightQuotaExceeded as exc:
            self.last_error = exc.code
            api_usage.record_usage(
                self._db,
                provider=PROVIDER_NAME,
                operation="catalog_card",
                success=False,
                counted_against_budget=False,
                cache_hit=False,
                request_fingerprint=cache_key,
                card_id=provider_card_id,
                error_code=exc.code,
            )
            return None
        except CardSightError as exc:
            self.last_error = exc.code
            api_usage.record_usage(
                self._db,
                provider=PROVIDER_NAME,
                operation="catalog_card",
                success=False,
                counted_against_budget=True,
                cache_hit=False,
                response_status=exc.status_code,
                request_fingerprint=cache_key,
                card_id=provider_card_id,
                error_code=exc.code,
            )
            return None
