"""Schemas for integration run history."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class IntegrationRunItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    source_identifier: Optional[str] = None
    row_number: Optional[int] = None
    status: str
    action: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    warning_message: Optional[str] = None
    created_at: datetime


class IntegrationRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    definition_id: Optional[str] = None
    integration_name: str
    integration_type: str
    direction: str
    source_system: str
    target_system: str
    status: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[float] = None
    received_count: int = 0
    created_count: int = 0
    updated_count: int = 0
    skipped_count: int = 0
    warning_count: int = 0
    failed_count: int = 0
    error_summary: Optional[str] = None


class IntegrationRunDetailResponse(IntegrationRunResponse):
    recent_issues: List[IntegrationRunItemResponse] = Field(default_factory=list)


class IntegrationRunListResponse(BaseModel):
    items: List[IntegrationRunResponse]
    total: int
    limit: int
    offset: int


class IntegrationRunItemListResponse(BaseModel):
    items: List[IntegrationRunItemResponse]
    total: int
    limit: int
    offset: int


class IntegrationSummaryResponse(BaseModel):
    total_recent_runs: int = 0
    successful: int = 0
    completed_with_warnings: int = 0
    failed: int = 0
