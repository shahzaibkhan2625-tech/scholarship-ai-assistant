"""Per-record state of the official-page confirmation step (004, ADR-0017, data-model.md).

One row per scholarship, created lazily the first time the step reaches a `listed` record. Its own table, not columns on
`scholarships`: what a record means stays a 004 matter, and the table is droppable (same reasoning as 003's
`classify_pending`). `last_reason` and `link_reason` are reason CLASSES, never page or provider text (003 FR-ERR-4)."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, SmallInteger, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.data.repositories.db import Base


class RecordConfirmation(Base):
    __tablename__ = "record_confirmation"
    __table_args__ = (Index("ix_record_confirmation_due", "state", "next_attempt_at"),)

    scholarship_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("scholarships.id", ondelete="CASCADE"), primary_key=True
    )
    # pending, not_found, fetch_failed, deferred, extracted, not_qualified, promoted
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", server_default="pending")
    official_page_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    # no_detail_link, ambiguous_link, off_domain_link, outside_prefix
    link_reason: Mapped[str | None] = mapped_column(String(24), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    backoff_level: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    page_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    truncated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # date, rolling, not_applicable, or NULL (unknown)
    deadline_kind: Mapped[str | None] = mapped_column(String(16), nullable=True)
    eligibility_grounded_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # 006 FR-PAGES-6: the hash of the ordered page fingerprints of the last run's page set; `page_fingerprint` stays the
    # intro page's own. The counts are of that run (skipped: for the cap, the size or robots).
    page_set_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pages_fetched: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    pages_skipped: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
