"""SQL for a record's official page set (006 FR-PAGES-3, FR-PAGES-7; data-model.md `record_page`).

SQL only. The set is replaced as a whole (delete, then insert) in the caller's transaction: nothing here commits."""

import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.record_page import RecordPage

__all__ = ["OUTCOMES", "ROLES", "PageRow", "list_for", "records_with_url", "replace_set"]

ROLES = ("intro", "eligibility", "apply", "funding", "documents", "other")
OUTCOMES = ("fetched", "fetch_failed", "robots_blocked", "skipped_cap", "skipped_size", "not_included")


@dataclass(frozen=True)
class PageRow:
    url: str
    role: str
    position: int
    outcome: str
    fingerprint: str | None = None
    truncated: bool = False
    fetched_at: datetime | None = None


def replace_set(db: Session, scholarship_id: uuid.UUID, pages: Sequence[PageRow]) -> None:
    for page in pages:  # checked before anything is deleted
        if page.role not in ROLES:
            raise ValueError("role must be a page role class")
        if page.outcome not in OUTCOMES:
            raise ValueError("outcome must be a page outcome class")
    db.execute(delete(RecordPage).where(RecordPage.scholarship_id == scholarship_id))
    db.add_all(RecordPage(scholarship_id=scholarship_id, **asdict(page)) for page in pages)
    db.flush()


def list_for(db: Session, scholarship_id: uuid.UUID) -> list[RecordPage]:
    stmt = (
        select(RecordPage)
        .where(RecordPage.scholarship_id == scholarship_id)
        .order_by(RecordPage.position, RecordPage.url)
    )
    return list(db.execute(stmt).scalars().all())


def records_with_url(db: Session, url: str) -> list[uuid.UUID]:
    """The ids of the records whose page set holds `url` (URL identity, a later batch)."""
    stmt = select(RecordPage.scholarship_id).where(RecordPage.url == url).distinct().order_by(RecordPage.scholarship_id)
    return list(db.execute(stmt).scalars().all())
