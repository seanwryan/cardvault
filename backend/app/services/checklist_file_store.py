"""Temporary server-side storage for checklist file preview tokens."""

from __future__ import annotations

import json
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status

from app.core.config import get_settings
from app.services.checklist_file_parse import ParsedWorkbook, SheetGrid


@dataclass
class PreviewTokenRecord:
    token: str
    card_set_id: str
    created_at: float
    expires_at: float
    file_name: str
    file_type: str
    checksum: str
    temp_path: Path
    sheets: Dict[str, List[List[Optional[str]]]] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    analysis: Dict[str, Any] = field(default_factory=dict)


_LOCK = threading.Lock()
_STORE: Dict[str, PreviewTokenRecord] = {}


def _upload_root() -> Path:
    root = Path(get_settings().checklist_upload_dir)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _purge_expired_locked(now: Optional[float] = None) -> None:
    ts = now if now is not None else time.time()
    expired = [token for token, rec in _STORE.items() if rec.expires_at <= ts]
    for token in expired:
        rec = _STORE.pop(token, None)
        if rec is not None:
            _delete_temp(rec.temp_path)


def _delete_temp(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except OSError:
        pass
    sidecar = path.with_suffix(path.suffix + ".json")
    try:
        if sidecar.exists():
            sidecar.unlink()
    except OSError:
        pass


def store_preview(
    *,
    card_set_id: str,
    parsed: ParsedWorkbook,
    raw_bytes: bytes,
    analysis: Optional[Dict[str, Any]] = None,
) -> str:
    settings = get_settings()
    now = time.time()
    with _LOCK:
        _purge_expired_locked(now)
        token = str(uuid.uuid4())
        temp_path = _upload_root() / f"{token}.{parsed.file_type}"
        temp_path.write_bytes(raw_bytes)
        # Do not persist prepared_rows into the JSON sidecar (can be large); keep in memory.
        analysis_payload = dict(analysis or {})
        prepared = analysis_payload.pop("prepared_rows", None)
        record = PreviewTokenRecord(
            token=token,
            card_set_id=card_set_id,
            created_at=now,
            expires_at=now + settings.checklist_upload_token_ttl_seconds,
            file_name=parsed.file_name,
            file_type=parsed.file_type,
            checksum=parsed.checksum,
            temp_path=temp_path,
            sheets={sheet.name: sheet.rows for sheet in parsed.sheets},
            warnings=list(parsed.warnings),
            analysis={**analysis_payload, "prepared_rows": prepared or []},
        )
        sidecar = {
            "token": token,
            "card_set_id": card_set_id,
            "file_name": parsed.file_name,
            "file_type": parsed.file_type,
            "checksum": parsed.checksum,
            "warnings": parsed.warnings,
            "sheets": record.sheets,
            "expires_at": record.expires_at,
            "analysis_summary": {
                k: analysis_payload.get(k)
                for k in (
                    "confidence",
                    "canonical_sheet",
                    "unique_row_count",
                    "counts_by_group",
                    "recommended_import_strategy",
                )
            },
        }
        temp_path.with_suffix(temp_path.suffix + ".json").write_text(
            json.dumps(sidecar), encoding="utf-8"
        )
        _STORE[token] = record
        return token


def get_preview(token: str, *, card_set_id: str) -> PreviewTokenRecord:
    now = time.time()
    with _LOCK:
        _purge_expired_locked(now)
        record = _STORE.get(token)
        if record is None or record.expires_at <= now:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "This import preview has expired. Upload the file again to continue."
                ),
            )
        if record.card_set_id != card_set_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This import token does not belong to this card set.",
            )
        return record


def parsed_from_record(record: PreviewTokenRecord) -> ParsedWorkbook:
    return ParsedWorkbook(
        file_name=record.file_name,
        file_type=record.file_type,
        checksum=record.checksum,
        sheets=[
            SheetGrid(name=name, rows=rows) for name, rows in record.sheets.items()
        ],
        warnings=list(record.warnings),
    )


def delete_preview(token: str) -> None:
    with _LOCK:
        record = _STORE.pop(token, None)
        if record is not None:
            _delete_temp(record.temp_path)


def clear_all_for_tests() -> None:
    with _LOCK:
        for record in list(_STORE.values()):
            _delete_temp(record.temp_path)
        _STORE.clear()
