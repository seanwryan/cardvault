"""Pydantic schemas for collections."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CollectionCreate(BaseModel):
    """Schema for creating a collection folder."""

    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    parent_id: Optional[str] = Field(default=None, max_length=36)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Name cannot be empty or whitespace only")
        return stripped

    @field_validator("description", mode="before")
    @classmethod
    def empty_description_to_none(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class CollectionUpdate(BaseModel):
    """Schema for partially updating a collection."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = None
    parent_id: Optional[str] = Field(default=None, max_length=36)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        stripped = value.strip()
        if not stripped:
            raise ValueError("Name cannot be empty or whitespace only")
        return stripped

    @field_validator("description", mode="before")
    @classmethod
    def empty_description_to_none(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class CollectionResponse(BaseModel):
    """Flat collection response with summary counts."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: Optional[str] = None
    parent_id: Optional[str] = None
    card_set_id: Optional[str] = None
    collection_type: str = "manual"
    card_set: Optional["CardSetSummary"] = None
    direct_card_count: int = 0
    child_count: int = 0
    created_at: datetime
    updated_at: datetime


class CardSetSummary(BaseModel):
    """Compact linked set metadata on collection responses."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    provider: str
    provider_set_id: Optional[str] = None
    provider_release_id: Optional[str] = None
    display_name: str
    year: Optional[str] = None
    sport: Optional[str] = None
    league: Optional[str] = None
    manufacturer: Optional[str] = None
    brand: Optional[str] = None
    set_name: Optional[str] = None
    release_name: Optional[str] = None
    expected_card_count: Optional[int] = None
    image_url: Optional[str] = None
    catalog_set_id: Optional[str] = None
    checklist_card_count: Optional[int] = None
    checklist_imported_at: Optional[datetime] = None
    checklist_last_refreshed_at: Optional[datetime] = None
    checklist_source_type: Optional[str] = None
    checklist_source_file_name: Optional[str] = None
    checklist_source_file_format: Optional[str] = None
    checklist_source_label: Optional[str] = None
    checklist_skipped_row_count: Optional[int] = None


class CollectionTreeNode(BaseModel):
    """A collection node with explicitly nested children.

    The tree is built in the service layer to a finite depth matching
    the stored hierarchy — the schema itself is not unbound recursion.
    """

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: Optional[str] = None
    parent_id: Optional[str] = None
    card_set_id: Optional[str] = None
    collection_type: str = "manual"
    card_set: Optional[CardSetSummary] = None
    direct_card_count: int = 0
    child_count: int = 0
    created_at: datetime
    updated_at: datetime
    children: List["CollectionTreeNode"] = Field(default_factory=list)


CollectionTreeNode.model_rebuild()
CollectionResponse.model_rebuild()


class CollectionTreeResponse(BaseModel):
    """Root-level tree payload."""

    collections: List[CollectionTreeNode]
