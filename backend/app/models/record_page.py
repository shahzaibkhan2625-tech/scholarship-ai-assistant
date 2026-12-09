"""The pages of a record's official page set (006 FR-PAGES-3, FR-PAGES-7; data-model.md B2).

One row per page of the LAST confirmation run: the set is replaced as a whole, it is a snapshot and not a history. The
found page is position 0 (`intro`) and is also still kept in `scholarships.official_scholarship_url`, so every reader of
that column is unaffected. A row holds a URL, classes and a fingerprint: never page text."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, SmallInteger, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.data.repositories.db import Base


class RecordPage(Base):
    __tablename__ = "record_page"
    __table_args__ = (
        UniqueConstraint("scholarship_id", "url", name="uq_record_page_scholarship_url"),
        Index("ix_record_page_scholarship_position", "scholarship_id", "position"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scholarship_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("scholarships.id", ondelete="CASCADE"), nullable=False
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # intro, eligibility, apply, funding, documents, other
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)  # 0 = the intro page
    fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)  # NULL when not fetched
    truncated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    # fetched, fetch_failed, robots_blocked, skipped_cap, skipped_size, not_included
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
