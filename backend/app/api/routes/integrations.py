"""Integration status and run history routes."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.catalog import CardSightStatusResponse
from app.schemas.cardsight_usage import CardSightUsageResponse
from app.schemas.integration import (
    IntegrationRunDetailResponse,
    IntegrationRunItemListResponse,
    IntegrationRunItemResponse,
    IntegrationRunListResponse,
    IntegrationSummaryResponse,
)
from app.services import cardsight_usage as usage_service
from app.services import integration_history as history
from app.services.valuation_refresh import cardsight_status

router = APIRouter(prefix="/api/integrations", tags=["Integrations"])


@router.get(
    "/cardsight/status",
    response_model=CardSightStatusResponse,
    summary="CardSight local usage status",
)
def get_cardsight_status(db: Session = Depends(get_db)) -> CardSightStatusResponse:
    """Return local CardSight integration status."""
    return CardSightStatusResponse.model_validate(cardsight_status(db))


@router.get(
    "/cardsight/usage",
    response_model=CardSightUsageResponse,
    summary="CardSight usage dashboard",
    description=(
        "Monthly budget, outbound calls by operation, cache hits, and recent "
        "calls. Never returns API keys or sensitive configuration."
    ),
)
def get_cardsight_usage(
    recent_limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> CardSightUsageResponse:
    return CardSightUsageResponse.model_validate(
        usage_service.cardsight_usage(db, recent_limit=recent_limit)
    )


@router.get(
    "/summary",
    response_model=IntegrationSummaryResponse,
    summary="Integration run summary",
)
def get_integration_summary(db: Session = Depends(get_db)) -> IntegrationSummaryResponse:
    return history.summary_stats(db)


@router.get(
    "/runs",
    response_model=IntegrationRunListResponse,
    summary="List integration runs",
)
def list_integration_runs(
    integration_type: Optional[str] = Query(default=None),
    run_status: Optional[str] = Query(default=None, alias="status"),
    direction: Optional[str] = Query(default=None),
    source_system: Optional[str] = Query(default=None),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> IntegrationRunListResponse:
    rows, total = history.list_runs(
        db,
        integration_type=integration_type,
        status_filter=run_status,
        direction=direction,
        source_system=source_system,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return IntegrationRunListResponse(
        items=[history.to_run_response(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/runs/{run_id}",
    response_model=IntegrationRunDetailResponse,
    summary="Get integration run detail",
)
def get_integration_run(
    run_id: str,
    db: Session = Depends(get_db),
) -> IntegrationRunDetailResponse:
    return history.get_run_detail(db, run_id)


@router.get(
    "/runs/{run_id}/items",
    response_model=IntegrationRunItemListResponse,
    summary="List integration run items",
)
def list_integration_run_items(
    run_id: str,
    item_status: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> IntegrationRunItemListResponse:
    rows, total = history.list_run_items(
        db,
        run_id,
        status_filter=item_status,
        limit=limit,
        offset=offset,
    )
    return IntegrationRunItemListResponse(
        items=[IntegrationRunItemResponse.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )
