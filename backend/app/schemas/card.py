"""Pydantic schemas for card create, update, and response."""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.card import ALLOWED_CONDITIONS, Sport
from app.services.card_images import media_url_for

CONDITION_ALIASES = {
    "nm": "near_mint",
    "near mint": "near_mint",
    "near-mint": "near_mint",
    "mint": "mint",
    "excellent": "excellent",
    "ex": "excellent",
    "very good": "very_good",
    "very_good": "very_good",
    "vg": "very_good",
    "good": "good",
    "fair": "fair",
    "poor": "poor",
    "unknown": "unknown",
}


def normalize_condition(value: object) -> object:
    """Normalize condition strings; allow legacy free-text for existing data."""
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        return None
    key = stripped.lower().replace("-", " ").replace("_", " ")
    key = " ".join(key.split())
    alias = CONDITION_ALIASES.get(key) or CONDITION_ALIASES.get(key.replace(" ", "_"))
    if alias:
        return alias
    snake = stripped.lower().replace(" ", "_").replace("-", "_")
    if snake in ALLOWED_CONDITIONS:
        return snake
    # Preserve legacy free-text values rather than rejecting inventory data.
    return stripped


class CardBase(BaseModel):
    """Shared card fields and validation rules."""

    sport: Sport
    player_name: str = Field(..., min_length=1, max_length=255)
    year: int = Field(..., ge=1800, le=2100)
    manufacturer: str = Field(..., min_length=1, max_length=255)
    set_name: str = Field(..., min_length=1, max_length=255)
    card_number: str = Field(..., min_length=1, max_length=64)
    team: Optional[str] = Field(default=None, max_length=255)
    parallel: Optional[str] = Field(default=None, max_length=255)
    subset: Optional[str] = Field(default=None, max_length=255)
    quantity: int = Field(default=1, ge=1)
    rookie_card: bool = False
    autograph: bool = False
    memorabilia: bool = False
    serial_number: Optional[int] = Field(default=None, ge=1)
    serial_total: Optional[int] = Field(default=None, ge=1)
    condition: Optional[str] = Field(default=None, max_length=128)
    grading_company: Optional[str] = Field(default=None, max_length=128)
    grade: Optional[str] = Field(default=None, max_length=64)
    purchase_price: Optional[Decimal] = Field(default=None, ge=0)
    purchase_date: Optional[date] = None
    estimated_value: Optional[Decimal] = Field(default=None, ge=0)
    storage_location: Optional[str] = Field(default=None, max_length=255)
    notes: Optional[str] = None
    favorite: bool = False
    for_trade: bool = False
    for_sale: bool = False
    wishlist: bool = False
    image_url: Optional[str] = Field(default=None, max_length=1024)
    local_image_path: Optional[str] = Field(default=None, max_length=512)
    local_image_thumb_path: Optional[str] = Field(default=None, max_length=512)
    collection_id: Optional[str] = Field(default=None, max_length=36)
    catalog_provider: Optional[str] = Field(default=None, max_length=64)
    catalog_card_id: Optional[str] = Field(default=None, max_length=128)
    valuation_source: Optional[str] = Field(default=None, max_length=64)
    valuation_updated_at: Optional[datetime] = None
    valuation_confidence: Optional[str] = Field(default=None, max_length=32)
    valuation_is_manual: bool = False

    @field_validator("player_name", "manufacturer", "set_name", "card_number")
    @classmethod
    def strip_required_strings(cls, value: str) -> str:
        """Normalize required string fields by stripping whitespace."""
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be empty or whitespace only")
        return stripped

    @field_validator("condition", mode="before")
    @classmethod
    def normalize_condition_value(cls, value: object) -> object:
        return normalize_condition(value)

    @field_validator(
        "team",
        "parallel",
        "subset",
        "grading_company",
        "grade",
        "storage_location",
        "notes",
        "image_url",
        "local_image_path",
        "local_image_thumb_path",
        "catalog_provider",
        "catalog_card_id",
        "valuation_source",
        "valuation_confidence",
        mode="before",
    )
    @classmethod
    def empty_optional_to_none(cls, value: object) -> object:
        """Treat blank optional strings as None."""
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class CardCreate(CardBase):
    """Schema for creating a new card."""

    checklist_entry_id: Optional[str] = Field(
        default=None,
        max_length=36,
        description="Local checklist CatalogCard.id to link on create",
    )

    @field_validator("checklist_entry_id", mode="before")
    @classmethod
    def empty_checklist_entry_to_none(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class CardUpdate(BaseModel):
    """Schema for partially updating an existing card.

    All fields are optional so clients can send only the fields to change.
    """

    sport: Optional[Sport] = None
    player_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    year: Optional[int] = Field(default=None, ge=1800, le=2100)
    manufacturer: Optional[str] = Field(default=None, min_length=1, max_length=255)
    set_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    card_number: Optional[str] = Field(default=None, min_length=1, max_length=64)
    team: Optional[str] = Field(default=None, max_length=255)
    parallel: Optional[str] = Field(default=None, max_length=255)
    subset: Optional[str] = Field(default=None, max_length=255)
    quantity: Optional[int] = Field(default=None, ge=1)
    rookie_card: Optional[bool] = None
    autograph: Optional[bool] = None
    memorabilia: Optional[bool] = None
    serial_number: Optional[int] = Field(default=None, ge=1)
    serial_total: Optional[int] = Field(default=None, ge=1)
    condition: Optional[str] = Field(default=None, max_length=128)
    grading_company: Optional[str] = Field(default=None, max_length=128)
    grade: Optional[str] = Field(default=None, max_length=64)
    purchase_price: Optional[Decimal] = Field(default=None, ge=0)
    purchase_date: Optional[date] = None
    estimated_value: Optional[Decimal] = Field(default=None, ge=0)
    storage_location: Optional[str] = Field(default=None, max_length=255)
    notes: Optional[str] = None
    favorite: Optional[bool] = None
    for_trade: Optional[bool] = None
    for_sale: Optional[bool] = None
    wishlist: Optional[bool] = None
    image_url: Optional[str] = Field(default=None, max_length=1024)
    local_image_path: Optional[str] = Field(default=None, max_length=512)
    local_image_thumb_path: Optional[str] = Field(default=None, max_length=512)
    collection_id: Optional[str] = Field(default=None, max_length=36)
    catalog_provider: Optional[str] = Field(default=None, max_length=64)
    catalog_card_id: Optional[str] = Field(default=None, max_length=128)
    valuation_source: Optional[str] = Field(default=None, max_length=64)
    valuation_updated_at: Optional[datetime] = None
    valuation_confidence: Optional[str] = Field(default=None, max_length=32)
    valuation_is_manual: Optional[bool] = None

    @field_validator("player_name", "manufacturer", "set_name", "card_number")
    @classmethod
    def strip_optional_required_strings(cls, value: Optional[str]) -> Optional[str]:
        """Normalize optional string fields when provided."""
        if value is None:
            return value
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be empty or whitespace only")
        return stripped

    @field_validator("condition", mode="before")
    @classmethod
    def normalize_condition_value(cls, value: object) -> object:
        return normalize_condition(value)

    @field_validator(
        "team",
        "parallel",
        "subset",
        "grading_company",
        "grade",
        "storage_location",
        "notes",
        "image_url",
        "local_image_path",
        "local_image_thumb_path",
        "catalog_provider",
        "catalog_card_id",
        "valuation_source",
        "valuation_confidence",
        mode="before",
    )
    @classmethod
    def empty_optional_to_none(cls, value: object) -> object:
        """Treat blank optional strings as None."""
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class CardResponse(CardBase):
    """Schema returned by card API endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    updated_at: datetime
    local_image_url: Optional[str] = None
    local_image_thumb_url: Optional[str] = None

    @model_validator(mode="after")
    def populate_media_urls(self) -> "CardResponse":
        self.local_image_url = media_url_for(self.local_image_path)
        self.local_image_thumb_url = media_url_for(self.local_image_thumb_path)
        return self


class CardSearchResponse(BaseModel):
    """Paginated card search response."""

    items: List[CardResponse]
    total: int
    limit: int
    offset: int
