"""Schemas for tracked card sets and set-backed collections."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.catalog import CatalogCardResponse


def _blank_to_none(value: object) -> object:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


class CardSetResponse(BaseModel):
    """Tracked set identity exposed to the API."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    provider: str
    provider_set_id: Optional[str] = None
    provider_release_id: Optional[str] = None
    canonical_name: str
    display_name: str
    year: Optional[str] = None
    sport: Optional[str] = None
    league: Optional[str] = None
    manufacturer: Optional[str] = None
    brand: Optional[str] = None
    set_name: Optional[str] = None
    release_name: Optional[str] = None
    description: Optional[str] = None
    expected_card_count: Optional[int] = None
    image_url: Optional[str] = None
    source_url: Optional[str] = None
    last_synced_at: Optional[datetime] = None
    catalog_set_id: Optional[str] = None
    checklist_card_count: Optional[int] = None
    checklist_imported_at: Optional[datetime] = None
    checklist_last_refreshed_at: Optional[datetime] = None
    checklist_source_type: Optional[str] = None
    checklist_source_file_name: Optional[str] = None
    checklist_source_file_format: Optional[str] = None
    checklist_source_label: Optional[str] = None
    checklist_source_sheet_names: Optional[str] = None
    checklist_import_mode: Optional[str] = None
    checklist_skipped_row_count: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    is_local: bool = True
    result_kind: Optional[str] = None


class CardSetSearchItem(BaseModel):
    """Normalized set/release search hit (local or external)."""

    id: Optional[str] = None
    provider: str
    provider_set_id: Optional[str] = None
    provider_release_id: Optional[str] = None
    display_name: str
    canonical_name: Optional[str] = None
    year: Optional[str] = None
    sport: Optional[str] = None
    league: Optional[str] = None
    manufacturer: Optional[str] = None
    brand: Optional[str] = None
    set_name: Optional[str] = None
    release_name: Optional[str] = None
    expected_card_count: Optional[int] = None
    image_url: Optional[str] = None
    is_local: bool = False
    result_kind: str = "release"
    provider_metadata: Optional[Dict[str, Any]] = None
    catalog_set_id: Optional[str] = None
    checklist_card_count: Optional[int] = None
    checklist_imported: bool = False


class CardSetSearchResponse(BaseModel):
    items: List[CardSetSearchItem] = Field(default_factory=list)
    provider: str = "local"
    cached: bool = False
    external_call_made: bool = False
    budget_remaining: Optional[int] = None
    warning: Optional[str] = None


class CreateCollectionFromCardSetRequest(BaseModel):
    """Create a set-backed child collection from a selected search result."""

    parent_id: Optional[str] = Field(default=None, max_length=36)
    provider: str = Field(..., min_length=1, max_length=64)
    provider_set_id: Optional[str] = Field(default=None, max_length=128)
    provider_release_id: Optional[str] = Field(default=None, max_length=128)
    display_name: str = Field(..., min_length=1, max_length=512)
    year: Optional[str] = Field(default=None, max_length=32)
    sport: Optional[str] = Field(default=None, max_length=64)
    league: Optional[str] = Field(default=None, max_length=64)
    manufacturer: Optional[str] = Field(default=None, max_length=255)
    brand: Optional[str] = Field(default=None, max_length=255)
    set_name: Optional[str] = Field(default=None, max_length=255)
    release_name: Optional[str] = Field(default=None, max_length=255)
    expected_card_count: Optional[int] = Field(default=None, ge=0)
    image_url: Optional[str] = Field(default=None, max_length=1024)
    provider_metadata: Optional[Dict[str, Any]] = None
    description: Optional[str] = None

    @field_validator("display_name")
    @classmethod
    def strip_display_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("display_name cannot be empty")
        return stripped

    @field_validator(
        "provider",
        "provider_set_id",
        "provider_release_id",
        "year",
        "sport",
        "league",
        "manufacturer",
        "brand",
        "set_name",
        "release_name",
        "image_url",
        "description",
        mode="before",
    )
    @classmethod
    def empty_to_none(cls, value: object) -> object:
        return _blank_to_none(value)


class ManualCardSetCreateRequest(BaseModel):
    """Create a manually defined set-backed collection without CardSight."""

    parent_id: Optional[str] = Field(default=None, max_length=36)
    display_name: str = Field(..., min_length=1, max_length=512)
    year: Optional[str] = None
    sport: Optional[str] = None
    league: Optional[str] = None
    manufacturer: Optional[str] = None
    brand: Optional[str] = None
    expected_card_count: Optional[int] = Field(default=None, ge=0)
    description: Optional[str] = None

    @field_validator("display_name")
    @classmethod
    def strip_display_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("display_name cannot be empty")
        return stripped

    @field_validator(
        "year",
        "sport",
        "league",
        "manufacturer",
        "brand",
        "description",
        mode="before",
    )
    @classmethod
    def empty_to_none(cls, value: object) -> object:
        return _blank_to_none(value)


class CardSetUpdateRequest(BaseModel):
    """Manual correction of tracked CardSet metadata."""

    display_name: Optional[str] = Field(default=None, min_length=1, max_length=512)
    year: Optional[str] = Field(default=None, max_length=32)
    sport: Optional[str] = Field(default=None, max_length=64)
    league: Optional[str] = Field(default=None, max_length=64)
    manufacturer: Optional[str] = Field(default=None, max_length=255)
    brand: Optional[str] = Field(default=None, max_length=255)
    set_name: Optional[str] = Field(default=None, max_length=255)
    release_name: Optional[str] = Field(default=None, max_length=255)
    expected_card_count: Optional[int] = Field(default=None, ge=0)
    image_url: Optional[str] = Field(default=None, max_length=1024)
    description: Optional[str] = None

    @field_validator("display_name")
    @classmethod
    def strip_display_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("display_name cannot be empty")
        return stripped

    @field_validator(
        "year",
        "sport",
        "league",
        "manufacturer",
        "brand",
        "set_name",
        "release_name",
        "image_url",
        "description",
        mode="before",
    )
    @classmethod
    def empty_to_none(cls, value: object) -> object:
        return _blank_to_none(value)


class CardSetEnrichmentResponse(BaseModel):
    card_set: CardSetResponse
    before: Dict[str, Any]
    after: Dict[str, Any]
    provider_response_fields: Dict[str, Any] = Field(default_factory=dict)
    normalized: Dict[str, Any] = Field(default_factory=dict)
    changed_fields: List[str] = Field(default_factory=list)
    external_call_made: bool = False
    skipped: bool = False
    skip_reason: Optional[str] = None


class ReleaseCardSearchResponse(BaseModel):
    results: List[CatalogCardResponse] = Field(default_factory=list)
    count: int = 0
    provider: str = "cardsight"
    cached: bool = False
    external_call_made: bool = False
    budget_remaining: Optional[int] = None
    warning: Optional[str] = None
    release_id: str
    source: Optional[str] = None


class ChecklistImportPreviewResponse(BaseModel):
    card_set_id: str
    provider_release_id: str
    estimated_card_count: Optional[int] = None
    estimated_pages: int = 1
    page_size: int = 100
    budget_remaining: Optional[int] = None
    already_imported: bool = False
    existing_card_count: Optional[int] = None
    warning: Optional[str] = None
    external_call_made: bool = False


class ChecklistImportResponse(BaseModel):
    card_set_id: str
    catalog_set_id: str
    cards_imported: int
    cards_skipped: int = 0
    pages_fetched: int = 0
    total_reported: Optional[int] = None
    checklist_imported_at: Optional[datetime] = None
    checklist_last_refreshed_at: Optional[datetime] = None
    external_call_made: bool = False


class ChecklistFilePreviewResponse(BaseModel):
    card_set_id: str
    import_token: str
    file_name: str
    file_type: str
    sheet_names: List[str] = Field(default_factory=list)
    selected_sheet: str
    detected_header_row: int = 0
    detected_columns: List[str] = Field(default_factory=list)
    sample_rows: List[Dict[str, Any]] = Field(default_factory=list)
    row_count_estimate: int = 0
    suggested_column_mapping: Dict[str, Optional[str]] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    already_imported: bool = False
    existing_card_count: Optional[int] = None
    checksum: Optional[str] = None
    analysis: Optional[Dict[str, Any]] = None


class ChecklistFileSheetPreviewRequest(BaseModel):
    import_token: str
    sheet_name: str
    header_row: int = Field(default=0, ge=0)


class ChecklistFileSheetPreviewResponse(BaseModel):
    sheet_name: str
    header_row: int
    detected_columns: List[str] = Field(default_factory=list)
    suggested_column_mapping: Dict[str, Optional[str]] = Field(default_factory=dict)
    sample_rows: List[Dict[str, Any]] = Field(default_factory=list)
    row_count_estimate: int = 0


class ChecklistFileImportRequest(BaseModel):
    import_token: str
    sheet_name: Optional[str] = None
    sheet_names: List[str] = Field(default_factory=list)
    header_row: int = Field(default=0, ge=0)
    column_mapping: Dict[str, Optional[str]] = Field(default_factory=dict)
    import_mode: str = Field(default="replace")
    duplicate_behavior: str = Field(default="skip")
    default_values: Dict[str, Optional[str]] = Field(default_factory=dict)
    use_sheet_as_subset: bool = True
    accept_metadata: Dict[str, bool] = Field(default_factory=dict)
    source_label: Optional[str] = None
    dry_run: bool = False
    smart_import: bool = False


class ChecklistFileDryRunResponse(BaseModel):
    card_set_id: str
    import_mode: str
    duplicate_behavior: str
    rows_read: int = 0
    rows_valid: int = 0
    rows_skipped: int = 0
    new_rows: int = 0
    updated_rows: int = 0
    duplicate_rows: int = 0
    ambiguous_rows: int = 0
    invalid_rows: int = 0
    unique_checklist_entries: int = 0
    metadata_suggestions: Dict[str, Optional[str]] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    preview_rows: List[Dict[str, Any]] = Field(default_factory=list)


class ChecklistFileImportResponse(BaseModel):
    card_set_id: str
    catalog_set_id: Optional[str] = None
    cards_imported: int = 0
    cards_updated: int = 0
    cards_skipped: int = 0
    checklist_card_count: int = 0
    checklist_imported_at: Optional[datetime] = None
    checklist_last_refreshed_at: Optional[datetime] = None
    import_mode: str
    links_preserved: int = 0
    links_lost: int = 0
    warnings: List[str] = Field(default_factory=list)
    provenance: Dict[str, Any] = Field(default_factory=dict)
    external_call_made: bool = False


class ChecklistReanalysisResponse(BaseModel):
    card_set_id: str
    catalog_set_id: Optional[str] = None
    message: str
    unchanged: int
    changed: int
    rookie_labels_added: int
    autograph_labels_confirmed: int
    memorabilia_labels_added: int = 0
    numbered_labels_added: int = 0
    links_before: int
    links_after: int
    links_broken: int
    rows_require_review: int
    summary_lines: List[str] = Field(default_factory=list)


class ParallelDefinitionItem(BaseModel):
    id: Optional[str] = None
    card_set_id: Optional[str] = None
    name: str
    serial_limit: Optional[int] = None
    one_of_one: bool = False
    sort_order: int = 0
    raw_line: Optional[str] = None


class ParallelDefinitionPreviewRequest(BaseModel):
    text: str = Field(..., min_length=1)


class ParallelDefinitionPreviewResponse(BaseModel):
    count: int = 0
    items: List[ParallelDefinitionItem] = Field(default_factory=list)


class ParallelDefinitionImportRequest(BaseModel):
    text: str = Field(..., min_length=1)
    replace: bool = True


class ParallelDefinitionImportResponse(BaseModel):
    card_set_id: str
    imported_count: int = 0
    created_count: int = 0
    replaced: bool = True
    items: List[ParallelDefinitionItem] = Field(default_factory=list)


class ParallelDefinitionListResponse(BaseModel):
    card_set_id: str
    items: List[ParallelDefinitionItem] = Field(default_factory=list)
    count: int = 0


class ChecklistVariantItem(BaseModel):
    id: Optional[str] = None
    card_set_id: Optional[str] = None
    checklist_group_id: Optional[str] = None
    name: str
    variant_type: str = "parallel"
    serial_limit: Optional[int] = None
    one_of_one: bool = False
    is_standard: bool = False
    sort_order: int = 0
    source_heading: Optional[str] = None
    raw_line: Optional[str] = None
    odds_text: Optional[str] = None
    source: Optional[str] = None


class ChecklistVariantCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    variant_type: str = "parallel"
    serial_limit: Optional[int] = Field(default=None, ge=1)
    one_of_one: bool = False
    is_standard: bool = False
    sort_order: Optional[int] = None


class ChecklistVariantUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    variant_type: Optional[str] = None
    serial_limit: Optional[int] = Field(default=None, ge=1)
    one_of_one: Optional[bool] = None
    is_standard: Optional[bool] = None
    sort_order: Optional[int] = None
    clear_serial_limit: bool = False


class ChecklistVariantListResponse(BaseModel):
    card_set_id: str
    checklist_group_id: str
    items: List[ChecklistVariantItem] = Field(default_factory=list)
    count: int = 0


class ChecklistGroupWithVariants(BaseModel):
    id: str
    card_set_id: str
    name: str
    category: str = "other"
    expected_card_count: Optional[int] = None
    sort_order: int = 0
    has_standard: bool = True
    match_method: Optional[str] = None
    match_confidence: Optional[str] = None
    variants: List[ChecklistVariantItem] = Field(default_factory=list)


class ChecklistGroupsResponse(BaseModel):
    card_set_id: str
    items: List[ChecklistGroupWithVariants] = Field(default_factory=list)
    count: int = 0


class CombinedImportPreviewResponse(BaseModel):
    checklist_entries_found: int = 0
    checklist_groups_found: int = 0
    master_list_groups_matched: int = 0
    variant_definitions_found: int = 0
    groups_needing_review: int = 0
    warnings: List[str] = Field(default_factory=list)
    master_list_present: bool = False
    groups: List[dict] = Field(default_factory=list)
    auto_accepted_groups: List[dict] = Field(default_factory=list)
    all_groups: List[dict] = Field(default_factory=list)
    xlsx_groups: List[dict] = Field(default_factory=list)
    import_token: Optional[str] = None
    dry_run: Optional[dict] = None
    status: Optional[str] = None
    interpretation: Optional[dict] = None
    ignored_diagnostics: List[dict] = Field(default_factory=list)
    ignored_line_count: int = 0
    discarded_candidates: List[dict] = Field(default_factory=list)


class CombinedImportConfirmResponse(BaseModel):
    checklist: dict
    master_list: dict
    status: str = "Imported"
    warnings: List[str] = Field(default_factory=list)
