"""Local database-backed catalog provider."""

from typing import List, Optional, Tuple

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.integrations.card_catalog.base import CardCatalogProvider, CatalogCard
from app.models.card import Sport
from app.models.catalog import CatalogCard as CatalogCardRow

PROVIDER_NAME = "local"


def _blank_to_none(value: str) -> Optional[str]:
    return value if value else None


def to_normalized(row: CatalogCardRow) -> CatalogCard:
    """Map an imported catalog row into the provider-normalized shape."""
    catalog_set = row.catalog_set
    year = catalog_set.year if catalog_set is not None else None
    if year is None and row.season:
        prefix = row.season.split("-")[0]
        year = int(prefix) if prefix.isdigit() else 0

    subset = (row.subset_name or row.subset or "").strip() or None
    return CatalogCard(
        provider=PROVIDER_NAME,
        provider_card_id=row.id,
        sport=row.sport,
        player_name=row.player_name,
        year=year or 0,
        manufacturer=row.manufacturer,
        set_name=row.product_name,
        card_number=row.card_number,
        team=row.team,
        parallel=_blank_to_none(row.parallel_name or row.parallel),
        rookie_card=row.rookie_card,
        autograph=row.autograph,
        memorabilia=row.memorabilia,
        image_url=None,
        available_price_estimates=None,
        subset=subset,
        checklist_entry_id=row.id,
        checklist_group=row.checklist_group,
        subset_name=subset,
        match_source="release",
        year_label=row.season if row.season and "-" in str(row.season) else None,
        card_number_available=bool((row.card_number or "").strip()),
    )


def _haystack(row: CatalogCardRow) -> str:
    return " ".join(
        [
            row.sport.value,
            row.season,
            row.manufacturer,
            row.product_name,
            row.card_number,
            row.player_name,
            row.team or "",
            row.subset or "",
            row.parallel or "",
            row.variation or "",
        ]
    ).lower()


def _score(row: CatalogCardRow, tokens: List[str], query_lower: str) -> int:
    """Rank local matches — higher is better."""
    player = row.player_name.lower()
    number = row.card_number.lower()
    season = row.season.lower()
    product = row.product_name.lower()
    manufacturer = row.manufacturer.lower()
    sport = row.sport.value.lower()
    team = (row.team or "").lower()

    score = 0
    if number and number in tokens:
        score += 100
    if query_lower == player or player == query_lower:
        score += 80
    if player in query_lower:
        score += 50
    if any(token in player for token in tokens):
        score += 40
    if season and any(token in season for token in tokens):
        score += 30
    if product and any(token in product.lower() for token in tokens):
        score += 25
    if manufacturer and any(token in manufacturer for token in tokens):
        score += 20
    if sport in tokens:
        score += 15
    if team and any(token in team for token in tokens):
        score += 10
    return score


class LocalCatalogProvider(CardCatalogProvider):
    """Search imported CatalogCard rows."""

    name = PROVIDER_NAME

    def __init__(self, db: Session) -> None:
        self._db = db

    def search(self, query: str, *, limit: int = 20) -> List[CatalogCard]:
        tokens = [token.lower() for token in query.strip().split() if token.strip()]
        if not tokens:
            return []

        filters = []
        for token in tokens:
            pattern = f"%{token}%"
            token_filters = [
                CatalogCardRow.player_name.ilike(pattern),
                CatalogCardRow.card_number.ilike(pattern),
                CatalogCardRow.season.ilike(pattern),
                CatalogCardRow.manufacturer.ilike(pattern),
                CatalogCardRow.product_name.ilike(pattern),
                CatalogCardRow.team.ilike(pattern),
                CatalogCardRow.subset.ilike(pattern),
                CatalogCardRow.parallel.ilike(pattern),
                CatalogCardRow.variation.ilike(pattern),
            ]
            try:
                sport_value = Sport(token)
                token_filters.append(CatalogCardRow.sport == sport_value)
            except ValueError:
                pass
            filters.append(or_(*token_filters))

        stmt = (
            select(CatalogCardRow)
            .options(joinedload(CatalogCardRow.catalog_set))
            .where(*filters)
        )
        rows = list(self._db.scalars(stmt).unique().all())
        query_lower = query.strip().lower()

        ranked: List[Tuple[int, CatalogCardRow]] = []
        for row in rows:
            if not all(token in _haystack(row) for token in tokens):
                continue
            ranked.append((_score(row, tokens, query_lower), row))

        ranked.sort(
            key=lambda item: (
                -item[0],
                item[1].player_name.lower(),
                item[1].card_number.lower(),
            )
        )
        return [to_normalized(row) for _, row in ranked[:limit]]

    def get_card(self, provider_card_id: str) -> Optional[CatalogCard]:
        row = self._db.scalars(
            select(CatalogCardRow)
            .options(joinedload(CatalogCardRow.catalog_set))
            .where(CatalogCardRow.id == provider_card_id)
        ).first()
        if row is None:
            return None
        return to_normalized(row)
