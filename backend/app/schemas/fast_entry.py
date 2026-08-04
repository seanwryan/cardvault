"""Schemas for Fast Add / checklist-first entry."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class FastEntryResult(BaseModel):
    checklist_entry_id: str
    card_number: str
    player_name: str
    team: Optional[str] = None
    subset: Optional[str] = None
    parallel: Optional[str] = None
    checklist_group: Optional[str] = None
    insert_name: Optional[str] = None
    rookie_card: bool = False
    autograph: bool = False
    memorabilia: bool = False
    is_numbered: bool = False
    serial_number_limit: Optional[int] = None
    print_run_text: Optional[str] = None
    display_labels: List[str] = Field(default_factory=list)
    source_record_id: Optional[str] = None
    already_owned: bool = False
    owned_quantity: int = 0
    owned_card_id: Optional[str] = None
    match_kind: str = "suggestion"
    score: int = 0


class FastEntrySearchResponse(BaseModel):
    collection_id: str
    checklist_imported: bool
    query: str
    normalized_query: str
    exact_match: bool = False
    ambiguous: bool = False
    results: List[FastEntryResult] = Field(default_factory=list)
    message: Optional[str] = None


class FastEntryCreateRequest(BaseModel):
    checklist_entry_id: str = Field(..., min_length=1, max_length=36)
    duplicate_behavior: Literal["increment_quantity", "separate_copy"] = (
        "increment_quantity"
    )
    # Optional ownership overrides for Add Copy (variant / serial).
    # When parallel is provided (including ""), it replaces the checklist row parallel.
    parallel: Optional[str] = Field(default=None, max_length=255)
    checklist_variant_id: Optional[str] = Field(default=None, max_length=36)
    serial_number: Optional[int] = Field(default=None, ge=1)
    serial_total: Optional[int] = Field(default=None, ge=1)


class FastEntryCreateResponse(BaseModel):
    action: Literal["created", "quantity_incremented"]
    card_id: str
    checklist_entry_id: str
    card_number: str
    player_name: str
    subset: Optional[str] = None
    team: Optional[str] = None
    quantity: int
    confirmation: str
    progress: dict
    unique_owned_count: int
    total_owned_copies: int
    missing_count: int


class FastEntryUndoRequest(BaseModel):
    card_id: str = Field(..., min_length=1, max_length=36)
    previous_quantity: Optional[int] = Field(default=None, ge=1)


class FastEntryUndoResponse(BaseModel):
    action: Literal["deleted", "quantity_decremented"]
    card_id: Optional[str] = None
    quantity: Optional[int] = None
    progress: dict
    unique_owned_count: int
    total_owned_copies: int
    missing_count: int
