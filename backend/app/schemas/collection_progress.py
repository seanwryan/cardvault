"""Schemas for set-backed collection progress and checklist browsing."""

from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class GroupProgress(BaseModel):
    owned: int = 0
    total: int = 0
    missing: int = 0
    percentage: Optional[float] = None


class SubsetProgress(BaseModel):
    name: str
    owned: int = 0
    total: int = 0
    missing: int = 0
    percentage: Optional[float] = None
    checklist_group: Optional[str] = None
    sort_order: int = 0


class CollectionProgressResponse(BaseModel):
    collection_id: str
    card_set_id: str
    checklist_imported: bool
    checklist_card_count: int = 0
    unique_owned_count: int = 0
    total_owned_copies: int = 0
    missing_count: int = 0
    duplicate_copy_count: int = 0
    unmatched_owned_count: int = 0
    ambiguous_owned_count: int = 0
    completion_percentage: Optional[float] = None
    groups: Dict[str, GroupProgress] = Field(default_factory=dict)
    full_release: GroupProgress = Field(default_factory=GroupProgress)
    subsets: List[SubsetProgress] = Field(default_factory=list)
    variant_groups: List[dict] = Field(default_factory=list)
    collection_stats_only: bool = False


class ChecklistItemResponse(BaseModel):
    id: Optional[str] = None
    card_number: Optional[str] = None
    player_name: Optional[str] = None
    team: Optional[str] = None
    subset: Optional[str] = None
    parallel: Optional[str] = None
    group: str = "other"
    image_url: Optional[str] = None
    owned: bool = False
    owned_quantity: int = 0
    owned_card_ids: List[str] = Field(default_factory=list)
    match_method: Optional[str] = None
    ambiguous: bool = False
    source_record_id: Optional[str] = None
    rookie_card: bool = False
    autograph: bool = False
    memorabilia: bool = False
    is_numbered: bool = False
    serial_number_limit: Optional[int] = None
    print_run_text: Optional[str] = None
    insert_name: Optional[str] = None
    display_labels: List[str] = Field(default_factory=list)


class ChecklistListResponse(BaseModel):
    items: List[ChecklistItemResponse] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 50
    collection_id: str
    card_set_id: str
    available_filters: Dict[str, bool] = Field(default_factory=dict)


class ChecklistLinkRequest(BaseModel):
    owned_card_id: str = Field(..., min_length=1, max_length=36)


class TrackedSetProgress(BaseModel):
    collection_id: str
    collection_name: str
    card_set_id: str
    display_name: str
    base_owned: int = 0
    base_total: int = 0
    base_percentage: Optional[float] = None
    full_owned: int = 0
    full_total: int = 0
    full_percentage: Optional[float] = None
    missing_count: int = 0
    completion_percentage: Optional[float] = None


class ProgressOverviewResponse(BaseModel):
    tracked_sets: List[TrackedSetProgress] = Field(default_factory=list)
    sets_in_progress: List[TrackedSetProgress] = Field(default_factory=list)
    most_complete_set: Optional[TrackedSetProgress] = None
    total_missing_across_tracked: int = 0
    recently_completed_cards: List[dict] = Field(default_factory=list)
