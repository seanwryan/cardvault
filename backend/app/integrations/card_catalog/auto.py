"""Auto catalog provider — CardSight, then local, then mock."""

from typing import List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from app.integrations.card_catalog.base import CardCatalogProvider, CatalogCard
from app.integrations.card_catalog.local import LocalCatalogProvider
from app.integrations.card_catalog.mock import MockCardCatalogProvider
from app.integrations.cardsight.catalog import CardSightCatalogProvider
from app.integrations.cardsight.client import CardSightClient

PROVIDER_NAME = "auto"


class AutoCatalogProvider(CardCatalogProvider):
    """Preferred production search order with safe fallbacks."""

    name = PROVIDER_NAME

    def __init__(
        self,
        db: Session,
        *,
        client: Optional[CardSightClient] = None,
    ) -> None:
        self._db = db
        self._cardsight = CardSightCatalogProvider(db, client=client)
        self._local = LocalCatalogProvider(db)
        self._mock = MockCardCatalogProvider()
        self.last_warning: Optional[str] = None
        self.fallback_used: bool = False

    def search(self, query: str, *, limit: int = 20) -> List[CatalogCard]:
        self.last_warning = None
        self.fallback_used = False
        results: List[CatalogCard] = []
        seen: Set[Tuple[str, str]] = set()

        def add_all(items: List[CatalogCard]) -> None:
            for item in items:
                # Deduplicate by provider identity only — never treat a local/mock
                # card as interchangeable with a CardSight card.
                key = (item.provider, item.provider_card_id)
                if key in seen:
                    continue
                seen.add(key)
                results.append(item)
                if len(results) >= limit:
                    return

        cardsight_results = self._cardsight.search(query, limit=limit)
        if self._cardsight.last_error:
            self.last_warning = self._cardsight.last_error
            self.fallback_used = True
        add_all(cardsight_results)

        if len(results) < limit:
            local_results = self._local.search(query, limit=limit)
            if local_results and (not cardsight_results or self._cardsight.last_error):
                self.fallback_used = True
            add_all(local_results)

        if len(results) < limit:
            mock_results = self._mock.search(query, limit=limit)
            if mock_results and not cardsight_results:
                self.fallback_used = True
            add_all(mock_results)

        return results[:limit]

    def get_card(self, provider_card_id: str) -> Optional[CatalogCard]:
        card = self._cardsight.get_card(provider_card_id)
        if card is not None:
            return card
        card = self._local.get_card(provider_card_id)
        if card is not None:
            return card
        return self._mock.get_card(provider_card_id)
