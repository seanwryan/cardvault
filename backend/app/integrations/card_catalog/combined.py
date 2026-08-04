"""Combined catalog provider — local first, then mock."""

from typing import List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from app.integrations.card_catalog.base import CardCatalogProvider, CatalogCard
from app.integrations.card_catalog.local import LocalCatalogProvider
from app.integrations.card_catalog.mock import MockCardCatalogProvider

PROVIDER_NAME = "combined"


class CombinedCatalogProvider(CardCatalogProvider):
    """Search local imports first, then include relevant mock results."""

    name = PROVIDER_NAME

    def __init__(self, db: Session) -> None:
        self._local = LocalCatalogProvider(db)
        self._mock = MockCardCatalogProvider()

    def search(self, query: str, *, limit: int = 20) -> List[CatalogCard]:
        local_results = self._local.search(query, limit=limit)
        mock_results = self._mock.search(query, limit=limit)

        merged: List[CatalogCard] = []
        seen: Set[Tuple[str, str]] = set()

        for item in local_results + mock_results:
            key = (item.provider, item.provider_card_id)
            # Also dedupe by identity fingerprint across providers.
            identity = (
                item.sport.value,
                item.year,
                item.manufacturer.lower(),
                item.set_name.lower(),
                item.card_number.lower(),
                item.player_name.lower(),
            )
            identity_key = ("identity", "|".join(str(part) for part in identity))
            if key in seen or identity_key in seen:
                continue
            seen.add(key)
            seen.add(identity_key)
            merged.append(item)
            if len(merged) >= limit:
                break

        return merged

    def get_card(self, provider_card_id: str) -> Optional[CatalogCard]:
        # Combined provider IDs are always scoped by the child provider name
        # via get_catalog_card(provider=...). This method is only used when
        # provider_name itself is "combined".
        local = self._local.get_card(provider_card_id)
        if local is not None:
            return local
        return self._mock.get_card(provider_card_id)
