"""Provider response cache and API usage tracking models."""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ApiUsageEvent(Base):
    """Record of an outbound or cached provider operation."""

    __tablename__ = "api_usage_events"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    operation: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    response_status: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    counted_against_budget: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    cache_hit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    request_fingerprint: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    card_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)


class ProviderCacheEntry(Base):
    """Cached provider JSON payload with expiry."""

    __tablename__ = "provider_cache_entries"
    __table_args__ = (
        UniqueConstraint(
            "provider",
            "operation",
            "cache_key",
            name="uq_provider_cache_entry",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    cache_key: Mapped[str] = mapped_column(String(128), nullable=False)
    response_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )


class CardValuationHistory(Base):
    """Historical valuation snapshots for inventory cards."""

    __tablename__ = "card_valuation_history"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    card_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    estimated_value: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    confidence: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
