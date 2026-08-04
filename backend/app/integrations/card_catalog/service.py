"""Card catalog service — provider selection and lookup helpers."""

from typing import List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.card_catalog.auto import AutoCatalogProvider
from app.integrations.card_catalog.base import CardCatalogProvider, CatalogCard
from app.integrations.card_catalog.combined import CombinedCatalogProvider
from app.integrations.card_catalog.local import LocalCatalogProvider
from app.integrations.card_catalog.mock import MockCardCatalogProvider
from app.integrations.cardsight.catalog import CardSightCatalogProvider
from app.integrations.cardsight.client import CardSightClient


def get_catalog_provider(
    provider_name: Optional[str] = None,
    *,
    db: Optional[Session] = None,
    client: Optional[CardSightClient] = None,
) -> CardCatalogProvider:
    """Return the configured catalog provider implementation."""
    settings = get_settings()
    name = (provider_name or settings.catalog_provider).lower()

    if name == "mock":
        return MockCardCatalogProvider()
    if name == "local":
        if db is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Local catalog provider requires a database session",
            )
        return LocalCatalogProvider(db)
    if name == "combined":
        if db is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Combined catalog provider requires a database session",
            )
        return CombinedCatalogProvider(db)
    if name in {"auto", "cardsight"}:
        if db is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Auto/CardSight catalog provider requires a database session",
            )
        if name == "cardsight":
            return CardSightCatalogProvider(db, client=client)
        return AutoCatalogProvider(db, client=client)

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Unknown catalog provider '{name}'",
    )


def search_catalog(
    query: str,
    *,
    limit: int = 20,
    db: Optional[Session] = None,
    provider: Optional[str] = None,
    client: Optional[CardSightClient] = None,
) -> Tuple[List[CatalogCard], Optional[str], bool]:
    """Search the active catalog provider.

    Returns (results, warning, fallback_used).
    """
    active = get_catalog_provider(provider, db=db, client=client)
    results = active.search(query, limit=limit)
    warning = getattr(active, "last_warning", None) or getattr(active, "last_error", None)
    fallback_used = bool(getattr(active, "fallback_used", False))
    return results, warning, fallback_used


def get_catalog_card(
    provider: str,
    provider_card_id: str,
    *,
    db: Optional[Session] = None,
    client: Optional[CardSightClient] = None,
) -> CatalogCard:
    """Fetch one normalized catalog card or raise 404."""
    name = provider.lower()
    if name == "mock":
        catalog: CardCatalogProvider = MockCardCatalogProvider()
    elif name == "local":
        if db is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Local catalog provider requires a database session",
            )
        catalog = LocalCatalogProvider(db)
    elif name == "combined":
        if db is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Combined catalog provider requires a database session",
            )
        catalog = CombinedCatalogProvider(db)
    elif name == "auto":
        if db is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Auto catalog provider requires a database session",
            )
        catalog = AutoCatalogProvider(db, client=client)
    elif name == "cardsight":
        if db is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="CardSight catalog provider requires a database session",
            )
        catalog = CardSightCatalogProvider(db, client=client)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown catalog provider '{provider}'",
        )

    card = catalog.get_card(provider_card_id)
    if card is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                f"Catalog card '{provider_card_id}' not found "
                f"for provider '{provider}'"
            ),
        )
    return card
