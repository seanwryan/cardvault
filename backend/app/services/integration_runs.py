"""Service for starting, recording, and completing integration runs."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.integration import IntegrationRun, IntegrationRunItem

RUN_STATUS_PENDING = "pending"
RUN_STATUS_RUNNING = "running"
RUN_STATUS_COMPLETED = "completed"
RUN_STATUS_COMPLETED_WITH_WARNINGS = "completed_with_warnings"
RUN_STATUS_FAILED = "failed"
RUN_STATUS_CANCELLED = "cancelled"

ITEM_STATUS_CREATED = "created"
ITEM_STATUS_UPDATED = "updated"
ITEM_STATUS_SKIPPED = "skipped"
ITEM_STATUS_WARNING = "warning"
ITEM_STATUS_FAILED = "failed"

SENSITIVE_KEYS = {
    "api_key",
    "apikey",
    "authorization",
    "auth",
    "token",
    "secret",
    "password",
    "x-api-key",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _sanitize_payload(payload: Optional[Any]) -> Optional[Any]:
    """Strip secrets from payloads before persistence."""
    if payload is None:
        return None
    if isinstance(payload, dict):
        cleaned = {}
        for key, value in payload.items():
            if str(key).lower() in SENSITIVE_KEYS:
                continue
            cleaned[key] = _sanitize_payload(value)
        return cleaned
    if isinstance(payload, list):
        return [_sanitize_payload(item) for item in payload]
    return payload


def start_run(
    db: Session,
    *,
    integration_name: str,
    integration_type: str,
    direction: str,
    source_system: str,
    target_system: str,
    definition_id: Optional[str] = None,
    metadata: Optional[dict] = None,
    commit: bool = True,
) -> IntegrationRun:
    """Create a running integration run."""
    run = IntegrationRun(
        definition_id=definition_id,
        integration_name=integration_name,
        integration_type=integration_type,
        direction=direction,
        source_system=source_system,
        target_system=target_system,
        status=RUN_STATUS_RUNNING,
        started_at=_utcnow(),
        metadata_json=json.dumps(_sanitize_payload(metadata), default=str)
        if metadata
        else None,
    )
    db.add(run)
    if commit:
        db.commit()
        db.refresh(run)
    else:
        db.flush()
    return run


def record_item(
    db: Session,
    run: IntegrationRun,
    *,
    status: str,
    row_number: Optional[int] = None,
    source_identifier: Optional[str] = None,
    action: Optional[str] = None,
    error_code: Optional[str] = None,
    error_message: Optional[str] = None,
    warning_message: Optional[str] = None,
    source_data: Optional[Any] = None,
    update_counts: bool = True,
    commit: bool = False,
) -> IntegrationRunItem:
    """Persist a row-level integration result."""
    item = IntegrationRunItem(
        run_id=run.id,
        source_identifier=source_identifier,
        row_number=row_number,
        status=status,
        action=action,
        error_code=error_code,
        error_message=error_message,
        warning_message=warning_message,
        source_data_json=json.dumps(_sanitize_payload(source_data), default=str)
        if source_data is not None
        else None,
        created_at=_utcnow(),
    )
    db.add(item)

    if update_counts:
        if status == ITEM_STATUS_CREATED:
            run.created_count += 1
        elif status == ITEM_STATUS_UPDATED:
            run.updated_count += 1
        elif status == ITEM_STATUS_SKIPPED:
            run.skipped_count += 1
        elif status == ITEM_STATUS_WARNING:
            run.warning_count += 1
        elif status == ITEM_STATUS_FAILED:
            run.failed_count += 1

    if commit:
        db.commit()
        db.refresh(item)
        db.refresh(run)
    else:
        db.flush()
    return item


def update_counts(
    db: Session,
    run: IntegrationRun,
    *,
    received_count: Optional[int] = None,
    created_count: Optional[int] = None,
    updated_count: Optional[int] = None,
    skipped_count: Optional[int] = None,
    warning_count: Optional[int] = None,
    failed_count: Optional[int] = None,
    commit: bool = False,
) -> IntegrationRun:
    """Overwrite count fields when the caller already reconciled totals."""
    if received_count is not None:
        run.received_count = received_count
    if created_count is not None:
        run.created_count = created_count
    if updated_count is not None:
        run.updated_count = updated_count
    if skipped_count is not None:
        run.skipped_count = skipped_count
    if warning_count is not None:
        run.warning_count = warning_count
    if failed_count is not None:
        run.failed_count = failed_count
    db.add(run)
    if commit:
        db.commit()
        db.refresh(run)
    else:
        db.flush()
    return run


def _resolve_completion_status(run: IntegrationRun, *, force_failed: bool = False) -> str:
    if force_failed:
        return RUN_STATUS_FAILED
    if run.failed_count > 0 or run.warning_count > 0:
        return RUN_STATUS_COMPLETED_WITH_WARNINGS
    return RUN_STATUS_COMPLETED


def complete_run(
    db: Session,
    run: IntegrationRun,
    *,
    error_summary: Optional[str] = None,
    metadata: Optional[dict] = None,
    force_failed: bool = False,
    commit: bool = True,
) -> IntegrationRun:
    """Mark a run completed and derive status from counts."""
    run.completed_at = _utcnow()
    run.status = _resolve_completion_status(run, force_failed=force_failed)
    if error_summary:
        run.error_summary = error_summary
    if metadata is not None:
        run.metadata_json = json.dumps(_sanitize_payload(metadata), default=str)
    db.add(run)
    if commit:
        db.commit()
        db.refresh(run)
    else:
        db.flush()
    return run


def fail_run(
    db: Session,
    run: IntegrationRun,
    *,
    error_summary: str,
    commit: bool = True,
) -> IntegrationRun:
    """Mark a run failed after an unexpected fatal exception."""
    run.completed_at = _utcnow()
    run.status = RUN_STATUS_FAILED
    run.error_summary = error_summary
    db.add(run)
    if commit:
        db.commit()
        db.refresh(run)
    else:
        db.flush()
    return run
