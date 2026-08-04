"""Query helpers for integration run history."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.integration import IntegrationRun, IntegrationRunItem
from app.schemas.integration import (
    IntegrationRunDetailResponse,
    IntegrationRunItemResponse,
    IntegrationRunResponse,
    IntegrationSummaryResponse,
)


def _duration_seconds(run: IntegrationRun) -> Optional[float]:
    if run.completed_at is None:
        return None
    start = run.started_at
    end = run.completed_at
    if start.tzinfo is None:
        start = start.replace(tzinfo=run.completed_at.tzinfo)
    return max((end - start).total_seconds(), 0.0)


def to_run_response(run: IntegrationRun) -> IntegrationRunResponse:
    return IntegrationRunResponse(
        id=run.id,
        definition_id=run.definition_id,
        integration_name=run.integration_name,
        integration_type=run.integration_type,
        direction=run.direction,
        source_system=run.source_system,
        target_system=run.target_system,
        status=run.status,
        started_at=run.started_at,
        completed_at=run.completed_at,
        duration_seconds=_duration_seconds(run),
        received_count=run.received_count,
        created_count=run.created_count,
        updated_count=run.updated_count,
        skipped_count=run.skipped_count,
        warning_count=run.warning_count,
        failed_count=run.failed_count,
        error_summary=run.error_summary,
    )


def list_runs(
    db: Session,
    *,
    integration_type: Optional[str] = None,
    status_filter: Optional[str] = None,
    direction: Optional[str] = None,
    source_system: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    limit: int = 50,
    offset: int = 0,
) -> Tuple[List[IntegrationRun], int]:
    limit = min(max(limit, 1), 200)
    offset = max(offset, 0)

    stmt = select(IntegrationRun)
    count_stmt = select(func.count()).select_from(IntegrationRun)

    if integration_type:
        stmt = stmt.where(IntegrationRun.integration_type == integration_type)
        count_stmt = count_stmt.where(IntegrationRun.integration_type == integration_type)
    if status_filter:
        stmt = stmt.where(IntegrationRun.status == status_filter)
        count_stmt = count_stmt.where(IntegrationRun.status == status_filter)
    if direction:
        stmt = stmt.where(IntegrationRun.direction == direction)
        count_stmt = count_stmt.where(IntegrationRun.direction == direction)
    if source_system:
        stmt = stmt.where(IntegrationRun.source_system.ilike(f"%{source_system}%"))
        count_stmt = count_stmt.where(
            IntegrationRun.source_system.ilike(f"%{source_system}%")
        )
    if date_from is not None:
        stmt = stmt.where(IntegrationRun.started_at >= date_from)
        count_stmt = count_stmt.where(IntegrationRun.started_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(IntegrationRun.started_at <= date_to)
        count_stmt = count_stmt.where(IntegrationRun.started_at <= date_to)

    total = int(db.scalar(count_stmt) or 0)
    rows = list(
        db.scalars(
            stmt.order_by(IntegrationRun.started_at.desc()).offset(offset).limit(limit)
        ).all()
    )
    return rows, total


def get_run(db: Session, run_id: str) -> IntegrationRun:
    run = db.get(IntegrationRun, run_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Integration run '{run_id}' not found",
        )
    return run


def get_run_detail(db: Session, run_id: str) -> IntegrationRunDetailResponse:
    run = get_run(db, run_id)
    issues = list(
        db.scalars(
            select(IntegrationRunItem)
            .where(
                IntegrationRunItem.run_id == run.id,
                IntegrationRunItem.status.in_(["failed", "warning", "skipped"]),
            )
            .order_by(IntegrationRunItem.created_at.desc())
            .limit(25)
        ).all()
    )
    base = to_run_response(run)
    return IntegrationRunDetailResponse(
        **base.model_dump(),
        recent_issues=[IntegrationRunItemResponse.model_validate(item) for item in issues],
    )


def list_run_items(
    db: Session,
    run_id: str,
    *,
    status_filter: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> Tuple[List[IntegrationRunItem], int]:
    get_run(db, run_id)
    limit = min(max(limit, 1), 200)
    offset = max(offset, 0)

    stmt = select(IntegrationRunItem).where(IntegrationRunItem.run_id == run_id)
    count_stmt = (
        select(func.count())
        .select_from(IntegrationRunItem)
        .where(IntegrationRunItem.run_id == run_id)
    )
    if status_filter:
        stmt = stmt.where(IntegrationRunItem.status == status_filter)
        count_stmt = count_stmt.where(IntegrationRunItem.status == status_filter)

    total = int(db.scalar(count_stmt) or 0)
    rows = list(
        db.scalars(
            stmt.order_by(IntegrationRunItem.created_at.asc())
            .offset(offset)
            .limit(limit)
        ).all()
    )
    return rows, total


def summary_stats(db: Session, *, recent_limit: int = 100) -> IntegrationSummaryResponse:
    rows = list(
        db.scalars(
            select(IntegrationRun)
            .order_by(IntegrationRun.started_at.desc())
            .limit(recent_limit)
        ).all()
    )
    return IntegrationSummaryResponse(
        total_recent_runs=len(rows),
        successful=sum(1 for r in rows if r.status == "completed"),
        completed_with_warnings=sum(
            1 for r in rows if r.status == "completed_with_warnings"
        ),
        failed=sum(1 for r in rows if r.status == "failed"),
    )
