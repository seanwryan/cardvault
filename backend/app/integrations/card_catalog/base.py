"""Normalized card catalog provider interfaces.

Providers must map their proprietary responses into these models so the
API never exposes vendor-specific shapes to the frontend.
"""

from abc import ABC, abstractmethod
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field

from app.models.card import Sport


class PriceEstimateTier(BaseModel):
    """Optional rough price tiers advertised by a catalog entry."""

    ungraded: Optional[Decimal] = None
    psa_8: Optional[Decimal] = None
    psa_9: Optional[Decimal] = None
    psa_10: Optional[Decimal] = None
    currency: str = "USD"


class CatalogCard(BaseModel):
    """Provider-normalized catalog card used throughout CardVault."""

    provider: str
    provider_card_id: str
    sport: Sport
    player_name: str
    year: int
    manufacturer: str
    set_name: str
    card_number: str
    team: Optional[str] = None
    parallel: Optional[str] = None
    rookie_card: bool = False
    autograph: bool = False
    memorabilia: bool = False
    image_url: Optional[str] = None
    available_price_estimates: Optional[PriceEstimateTier] = None
    provider_release_id: Optional[str] = None
    release_name: Optional[str] = None
    subset: Optional[str] = None
    """Season/display year when more specific than the integer year (e.g. 2025-26)."""
    year_label: Optional[str] = None
    card_number_available: bool = True
    """Where the match came from: release checklist vs broad catalog."""
    match_source: Optional[str] = None
    """Local CatalogCard.id when this result is an imported checklist row."""
    checklist_entry_id: Optional[str] = None
    checklist_group: Optional[str] = None
    subset_name: Optional[str] = None


class CardCatalogProvider(ABC):
    """Abstract catalog search/lookup provider."""

    name: str

    @abstractmethod
    def search(self, query: str, *, limit: int = 20) -> List[CatalogCard]:
        """Search catalog cards by free-text query."""

    @abstractmethod
    def get_card(self, provider_card_id: str) -> Optional[CatalogCard]:
        """Fetch one catalog card by provider identifier."""
