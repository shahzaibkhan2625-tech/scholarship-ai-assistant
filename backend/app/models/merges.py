"""Support tables of feature 004 that are written by operator commands and by the migration (data-model.md).

`ScholarshipMerge`: audit trail of the duplicate merge and the work list for re-pointing Qdrant points.
`VerificationReclassification`: written and filled ONLY by the trustworthy-records migration, so its one non-additive
data step can be undone (`alembic downgrade -1` restores from it). Droppable once 004 is accepted."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.data.repositories.db import Base


class ScholarshipMerge(Base):
    __tablename__ = "scholarship_merges"
    __table_args__ = (Index("ix_scholarship_merges_survivor", "survivor_id"),)

    # The merged-away id: not a foreign key, the row is deleted.
    loser_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    survivor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("scholarships.id"), nullable=False)
    merged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    qdrant_repointed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")


class VerificationReclassification(Base):
    __tablename__ = "verification_reclassification"

    scholarship_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("scholarships.id", ondelete="CASCADE"), primary_key=True
    )
    previous_verification_status: Mapped[str] = mapped_column(String(11), nullable=False)
    previous_lifecycle_status: Mapped[str] = mapped_column(String(18), nullable=False)
    migrated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
