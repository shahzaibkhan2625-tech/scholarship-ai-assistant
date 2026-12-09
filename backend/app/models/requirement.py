import uuid
from enum import StrEnum

from sqlalchemy import Boolean, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.data.repositories.db import Base


class RequirementCategory(StrEnum):
    ELIGIBILITY = "eligibility"
    ACADEMIC = "academic"
    GPA = "gpa"
    LANGUAGE = "language"
    TEST = "test"
    AGE = "age"
    EXPERIENCE = "experience"
    NATIONALITY = "nationality"
    RESEARCH = "research"
    OTHER = "other"


class Requirement(Base):
    __tablename__ = "requirements"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scholarship_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("scholarships.id"), nullable=False, index=True
    )
    category: Mapped[RequirementCategory] = mapped_column(
        Enum(RequirementCategory, name="requirement_category", native_enum=False), nullable=False
    )
    key: Mapped[str] = mapped_column(String, nullable=False)
    value: Mapped[object | None] = mapped_column(JSONB, nullable=True)
    mandatory: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    value_status: Mapped[str] = mapped_column(String, nullable=False)
    confidence: Mapped[str] = mapped_column(String, nullable=False)
    # 004 FR-VERIFY-9: the grounded verbatim quote (at most 300 characters) the value was found in.
    evidence_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 006 FR-PAGES-4: the page of the record's page set in which the quote was re-found (NULL for facts stored before 006).
    evidence_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    scholarship: Mapped["Scholarship"] = relationship(back_populates="requirements")  # noqa: F821
