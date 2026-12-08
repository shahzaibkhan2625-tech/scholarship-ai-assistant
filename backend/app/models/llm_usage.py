"""LLM usage rows (006, data-model.md B1): one row per provider call that was made.

System-owned, no `user_id`. A row holds numbers only: the request type, the priority class, the source the call served (when
there is one), the model name and the token counts. No prompt, no reply, no page text and no user data is stored here
(FR-TOKEN-1). A number the provider did not return is NULL, never 0 (FR-TOKEN-2); embeds on the Developer API return no
token count at all, so an embed row carries `input_chars` and `measured = false` (research R-3, deviation N-1).
A refused or deferred call made no request and has no row: it lives only in the budget ledger."""

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.data.repositories.db import Base


class LlmUsage(Base):
    __tablename__ = "llm_usage"
    __table_args__ = (
        Index("ix_llm_usage_day", "budget_day", "request_type", "priority_class"),
        Index("ix_llm_usage_source_day", "source_id", "budget_day"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    budget_day: Mapped[date] = mapped_column(Date, nullable=False)
    request_type: Mapped[str] = mapped_column(String(16), nullable=False)  # generate | embed
    priority_class: Mapped[str] = mapped_column(String(24), nullable=False)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("source_registry.id", ondelete="SET NULL"), nullable=True
    )
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    thinking_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    input_chars: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # true only when the provider returned both the input and the output token counts (generate)
    measured: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    outcome: Mapped[str] = mapped_column(String(24), nullable=False, server_default="ok")  # ok | provider_error
