"""Provider cache helpers."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.provider_infra import ProviderCacheEntry


def normalize_query(query: str) -> str:
    """Normalize free-text for cache keys and duplicate detection.

    - trim + lowercase
    - collapse repeated whitespace
    - normalize common punctuation to spaces
    - strip leading # from card-number-like tokens
    """
    text = (query or "").strip().lower()
    text = re.sub(r"[#]+", " ", text)
    text = re.sub(r"[^\w\s\-./]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_card_number(value: str) -> str:
    """Treat equivalent card numbers consistently for cache keys."""
    text = (value or "").strip().lower()
    text = text.lstrip("#").strip()
    text = re.sub(r"\s+", "", text)
    return text


def fingerprint(*parts: Any) -> str:
    payload = "|".join("" if part is None else str(part) for part in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def get_cache_entry(
    db: Session,
    *,
    provider: str,
    operation: str,
    cache_key: str,
) -> Optional[ProviderCacheEntry]:
    entry = db.scalars(
        select(ProviderCacheEntry).where(
            ProviderCacheEntry.provider == provider,
            ProviderCacheEntry.operation == operation,
            ProviderCacheEntry.cache_key == cache_key,
        )
    ).first()
    if entry is None:
        return None
    now = datetime.now(timezone.utc)
    expires = entry.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= now:
        db.delete(entry)
        db.commit()
        return None
    return entry


def read_cache_json(
    db: Session,
    *,
    provider: str,
    operation: str,
    cache_key: str,
) -> Optional[Any]:
    entry = get_cache_entry(
        db,
        provider=provider,
        operation=operation,
        cache_key=cache_key,
    )
    if entry is None:
        return None
    try:
        return json.loads(entry.response_json)
    except json.JSONDecodeError:
        return None


def write_cache_json(
    db: Session,
    *,
    provider: str,
    operation: str,
    cache_key: str,
    payload: Any,
    ttl: timedelta,
) -> ProviderCacheEntry:
    now = datetime.now(timezone.utc)
    expires = now + ttl
    existing = db.scalars(
        select(ProviderCacheEntry).where(
            ProviderCacheEntry.provider == provider,
            ProviderCacheEntry.operation == operation,
            ProviderCacheEntry.cache_key == cache_key,
        )
    ).first()
    body = json.dumps(payload, default=str)
    if existing is not None:
        existing.response_json = body
        existing.created_at = now
        existing.expires_at = expires
        db.add(existing)
        db.commit()
        db.refresh(existing)
        return existing

    entry = ProviderCacheEntry(
        provider=provider,
        operation=operation,
        cache_key=cache_key,
        response_json=body,
        created_at=now,
        expires_at=expires,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
