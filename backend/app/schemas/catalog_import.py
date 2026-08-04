"""Schemas for local catalog sets and CSV import."""

from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.card import Sport


class CatalogSetResponse(BaseModel):
    """Imported catalog set with card count."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    sport: Sport
    season: str
    year: Optional[int] = None
    manufacturer: str
    product_name: str
    release_name: Optional[str] = None
    source_name: str
    source_url: Optional[str] = None
    source_date: Optional[date] = None
    imported_at: datetime
    created_at: datetime
    updated_at: datetime
    card_count: int = 0


class CatalogSetCardResponse(BaseModel):
    """Card row within an imported set."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    catalog_set_id: str
    sport: Sport
    season: str
    manufacturer: str
    product_name: str
    card_number: str
    player_name: str
    team: Optional[str] = None
    subset: Optional[str] = None
    parallel: Optional[str] = None
    rookie_card: bool
    autograph: bool
    memorabilia: bool
    variation: Optional[str] = None
    notes: Optional[str] = None
    source_record_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ImportRowError(BaseModel):
    """Row-level validation error."""

    row_number: int
    message: str
    raw: Optional[dict] = None


class CatalogImportSummary(BaseModel):
    """Result of validate or import."""

    valid: int = 0
    invalid: int = 0
    duplicate: int = 0
    inserted: int = 0
    skipped: int = 0
    errors: List[ImportRowError] = Field(default_factory=list)
    dry_run: bool = False
    confirmed: bool = False
    integration_run_id: Optional[str] = None
    received_count: int = 0
    warning_count: int = 0
    failed_count: int = 0


CSV_COLUMNS: List[str] = [
    "sport",
    "season",
    "year",
    "manufacturer",
    "product_name",
    "release_name",
    "card_number",
    "player_name",
    "team",
    "subset",
    "parallel",
    "rookie_card",
    "autograph",
    "memorabilia",
    "variation",
    "notes",
    "source_name",
    "source_url",
    "source_date",
    "source_record_id",
]

REQUIRED_CSV_COLUMNS: List[str] = [
    "sport",
    "season",
    "manufacturer",
    "product_name",
    "card_number",
    "player_name",
    "source_name",
]
