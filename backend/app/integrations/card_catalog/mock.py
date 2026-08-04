"""Deterministic mock card catalog for development and tests."""

from decimal import Decimal
from typing import Dict, List, Optional

from app.integrations.card_catalog.base import (
    CardCatalogProvider,
    CatalogCard,
    PriceEstimateTier,
)
from app.models.card import Sport

PROVIDER_NAME = "mock"


def _tiers(
    ungraded: str,
    psa_8: str,
    psa_9: str,
    psa_10: str,
) -> PriceEstimateTier:
    return PriceEstimateTier(
        ungraded=Decimal(ungraded),
        psa_8=Decimal(psa_8),
        psa_9=Decimal(psa_9),
        psa_10=Decimal(psa_10),
        currency="USD",
    )


MOCK_CATALOG: Dict[str, CatalogCard] = {
    "mock-bball-iverson-1996-topps-171": CatalogCard(
        provider=PROVIDER_NAME,
        provider_card_id="mock-bball-iverson-1996-topps-171",
        sport=Sport.BASKETBALL,
        player_name="Allen Iverson",
        year=1996,
        manufacturer="Topps",
        set_name="Topps",
        card_number="171",
        team="Philadelphia 76ers",
        parallel=None,
        rookie_card=True,
        autograph=False,
        memorabilia=False,
        image_url="https://placehold.co/240x336/1f2937/f8fafc?text=Iverson+RC",
        available_price_estimates=_tiers("85.00", "220.00", "450.00", "1800.00"),
    ),
    "mock-base-jeter-1993-topps-98": CatalogCard(
        provider=PROVIDER_NAME,
        provider_card_id="mock-base-jeter-1993-topps-98",
        sport=Sport.BASEBALL,
        player_name="Derek Jeter",
        year=1993,
        manufacturer="Topps",
        set_name="Topps",
        card_number="98",
        team="New York Yankees",
        parallel=None,
        rookie_card=True,
        autograph=False,
        memorabilia=False,
        image_url="https://placehold.co/240x336/0f172a/f8fafc?text=Jeter+RC",
        available_price_estimates=_tiers("40.00", "120.00", "275.00", "950.00"),
    ),
    "mock-bball-jordan-1986-fleer-57": CatalogCard(
        provider=PROVIDER_NAME,
        provider_card_id="mock-bball-jordan-1986-fleer-57",
        sport=Sport.BASKETBALL,
        player_name="Michael Jordan",
        year=1986,
        manufacturer="Fleer",
        set_name="Fleer",
        card_number="57",
        team="Chicago Bulls",
        parallel=None,
        rookie_card=True,
        autograph=False,
        memorabilia=False,
        image_url="https://placehold.co/240x336/7f1d1d/f8fafc?text=Jordan+RC",
        available_price_estimates=_tiers("4500.00", "12000.00", "28000.00", "95000.00"),
    ),
    "mock-bball-curry-2009-chrome-101": CatalogCard(
        provider=PROVIDER_NAME,
        provider_card_id="mock-bball-curry-2009-chrome-101",
        sport=Sport.BASKETBALL,
        player_name="Stephen Curry",
        year=2009,
        manufacturer="Topps",
        set_name="Chrome",
        card_number="101",
        team="Golden State Warriors",
        parallel="Refractor",
        rookie_card=True,
        autograph=False,
        memorabilia=False,
        image_url="https://placehold.co/240x336/1e3a5f/f8fafc?text=Curry+Refractor",
        available_price_estimates=_tiers("350.00", "700.00", "1400.00", "4200.00"),
    ),
    "mock-bball-lebron-2003-ud-1": CatalogCard(
        provider=PROVIDER_NAME,
        provider_card_id="mock-bball-lebron-2003-ud-1",
        sport=Sport.BASKETBALL,
        player_name="LeBron James",
        year=2003,
        manufacturer="Upper Deck",
        set_name="Exquisite Collection",
        card_number="1",
        team="Cleveland Cavaliers",
        parallel=None,
        rookie_card=True,
        autograph=True,
        memorabilia=True,
        image_url="https://placehold.co/240x336/312e81/f8fafc?text=LeBron+Exquisite",
        available_price_estimates=_tiers("25000.00", "45000.00", "80000.00", "175000.00"),
    ),
    "mock-bball-giannis-2013-prizm-290": CatalogCard(
        provider=PROVIDER_NAME,
        provider_card_id="mock-bball-giannis-2013-prizm-290",
        sport=Sport.BASKETBALL,
        player_name="Giannis Antetokounmpo",
        year=2013,
        manufacturer="Panini",
        set_name="Prizm",
        card_number="290",
        team="Milwaukee Bucks",
        parallel="Silver",
        rookie_card=True,
        autograph=False,
        memorabilia=False,
        image_url="https://placehold.co/240x336/14532d/f8fafc?text=Giannis+Silver",
        available_price_estimates=_tiers("280.00", "550.00", "1100.00", "3200.00"),
    ),
    "mock-base-trout-2011-update-us175": CatalogCard(
        provider=PROVIDER_NAME,
        provider_card_id="mock-base-trout-2011-update-us175",
        sport=Sport.BASEBALL,
        player_name="Mike Trout",
        year=2011,
        manufacturer="Topps",
        set_name="Update",
        card_number="US175",
        team="Los Angeles Angels",
        parallel=None,
        rookie_card=True,
        autograph=False,
        memorabilia=False,
        image_url="https://placehold.co/240x336/7c2d12/f8fafc?text=Trout+RC",
        available_price_estimates=_tiers("250.00", "600.00", "1400.00", "4500.00"),
    ),
    "mock-base-judge-2017-chrome-169": CatalogCard(
        provider=PROVIDER_NAME,
        provider_card_id="mock-base-judge-2017-chrome-169",
        sport=Sport.BASEBALL,
        player_name="Aaron Judge",
        year=2017,
        manufacturer="Topps",
        set_name="Chrome",
        card_number="169",
        team="New York Yankees",
        parallel="Prism Refractor",
        rookie_card=True,
        autograph=False,
        memorabilia=False,
        image_url="https://placehold.co/240x336/1e293b/f8fafc?text=Judge+Prism",
        available_price_estimates=_tiers("90.00", "180.00", "360.00", "950.00"),
    ),
    "mock-base-ohtani-2018-bowman-1": CatalogCard(
        provider=PROVIDER_NAME,
        provider_card_id="mock-base-ohtani-2018-bowman-1",
        sport=Sport.BASEBALL,
        player_name="Shohei Ohtani",
        year=2018,
        manufacturer="Bowman",
        set_name="Chrome",
        card_number="1",
        team="Los Angeles Angels",
        parallel=None,
        rookie_card=True,
        autograph=False,
        memorabilia=False,
        image_url="https://placehold.co/240x336/0c4a6e/f8fafc?text=Ohtani+Chrome",
        available_price_estimates=_tiers("180.00", "320.00", "650.00", "1800.00"),
    ),
    "mock-base-soto-2018-update-us300": CatalogCard(
        provider=PROVIDER_NAME,
        provider_card_id="mock-base-soto-2018-update-us300",
        sport=Sport.BASEBALL,
        player_name="Juan Soto",
        year=2018,
        manufacturer="Topps",
        set_name="Update",
        card_number="US300",
        team="Washington Nationals",
        parallel="Gold Parallel",
        rookie_card=True,
        autograph=False,
        memorabilia=False,
        image_url="https://placehold.co/240x336/854d0e/f8fafc?text=Soto+Gold",
        available_price_estimates=_tiers("75.00", "160.00", "320.00", "900.00"),
    ),
}


class MockCardCatalogProvider(CardCatalogProvider):
    """In-memory catalog with deterministic keyword search."""

    name = PROVIDER_NAME

    def __init__(self, catalog: Optional[Dict[str, CatalogCard]] = None) -> None:
        self._catalog = catalog if catalog is not None else MOCK_CATALOG

    def search(self, query: str, *, limit: int = 20) -> List[CatalogCard]:
        tokens = [token.lower() for token in query.strip().split() if token.strip()]
        if not tokens:
            return []

        matches: List[CatalogCard] = []
        for card in self._catalog.values():
            haystack = " ".join(
                [
                    card.sport.value,
                    card.player_name,
                    str(card.year),
                    card.manufacturer,
                    card.set_name,
                    card.card_number,
                    card.team or "",
                    card.parallel or "",
                ]
            ).lower()
            if all(token in haystack for token in tokens):
                matches.append(card)

        matches.sort(key=lambda item: (item.year, item.player_name, item.card_number))
        return matches[:limit]

    def get_card(self, provider_card_id: str) -> Optional[CatalogCard]:
        return self._catalog.get(provider_card_id)
