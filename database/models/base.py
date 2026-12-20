"""SQLAlchemy declarative base and shared column helpers."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    """Return timezone-aware local/UTC timestamp for consistent DB persistence."""
    return datetime.now().astimezone()


class Base(DeclarativeBase):
    """Base ORM class for all VORTEX tables."""


class TimestampMixin:
    """Reusable created_at / updated_at timestamp columns."""

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )
