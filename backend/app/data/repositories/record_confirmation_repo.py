"""SQL for the per-record state of the official-page confirmation step (004, data-model.md `record_confirmation`).

SQL only. Rows are created lazily the first time the step reaches a `listed` record. The due list is the `listed`
records, those with no row or no next attempt first, then the oldest `next_attempt_at`. `attempts` counts only requests
that reached the provider (a gate refusal, a missing link or a failed fetch is not an attempt). Back-off reuses 003's
`cadence.backoff_minutes`. Only reason CLASSES are accepted: a free-text reason (provider text, page text, a URL) raises
`ValueError`, so none can ever be stored (003 FR-ERR-4)."""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.record_confirmation import RecordConfirmation
from app.models.scholarship import Scholarship, VerificationStatus
from app.services.cadence import backoff_minutes

__all__ = [
    "LINK_REASONS",
    "REASONS",
    "STATES",
    "UNSET",
    "count_by_reason",
    "count_by_state",
    "get",
    "get_or_create",
    "list_due",
    "record_outcome",
]

STATES = ("pending", "not_found", "fetch_failed", "deferred", "extracted", "not_qualified", "promoted")
LINK_REASONS = ("no_detail_link", "ambiguous_link", "off_domain_link", "outside_prefix")
REASONS = (
    "page_truncated",
    "no_deadline",
    "no_eligibility",
    "provider_quota",
    "provider_error",
    "provider_parse",
    "fetch_error",
    "gate_deferred",
    "source_not_approved",  # no registry-approved source can vouch for the page
    "record_conflicting",
    "no_official_page",
    # 006: why a page set did not qualify its record
    "page_set_partial",  # a page of the programme was over the cap or not allowed to be read
    "page_set_size",  # a page did not fit the model input limit
    "sibling_fetch_failed",
    "sibling_robots_blocked",
    "sibling_deadline_conflict",  # plan P-19: the pages state different deadlines
)
_RETRY_STATES = frozenset({"not_found", "fetch_failed", "deferred", "not_qualified"})


class _Unset:
    def __repr__(self) -> str:
        return "UNSET"


UNSET = _Unset()  # "leave this stored page fact as it is" (None means "clear it")


def get(db: Session, scholarship_id: uuid.UUID) -> RecordConfirmation | None:
    return db.get(RecordConfirmation, scholarship_id)


def get_or_create(db: Session, scholarship_id: uuid.UUID) -> RecordConfirmation:
    row = db.get(RecordConfirmation, scholarship_id)
    if row is None:
        row = RecordConfirmation(
            scholarship_id=scholarship_id, state="pending", attempts=0, backoff_level=0, truncated=False,
            eligibility_grounded_count=0,
        )
        db.add(row)
        db.flush()
    return row


def list_due(db: Session, now: datetime, limit: int) -> list[uuid.UUID]:
    """Ids of the `listed` records the step may look at now, oldest first. A record with no row, or with no next
    attempt, comes before any with a time; a promoted record is never due; one waiting for its time is not due yet."""
    stmt = (
        select(Scholarship.id)
        .outerjoin(RecordConfirmation, RecordConfirmation.scholarship_id == Scholarship.id)
        .where(
            Scholarship.verification_status == VerificationStatus.LISTED,
            (RecordConfirmation.scholarship_id.is_(None))
            | (
                (RecordConfirmation.state != "promoted")
                & (RecordConfirmation.next_attempt_at.is_(None) | (RecordConfirmation.next_attempt_at <= now))
            ),
        )
        .order_by(RecordConfirmation.next_attempt_at.asc().nulls_first(), Scholarship.retrieved_at.asc(), Scholarship.id.asc())
        .limit(limit)
    )
    return list(db.execute(stmt).scalars().all())


def list_not_qualified_with_page(db: Session, limit: int) -> list[RecordConfirmation]:
    """The rows of `listed` records whose own page was found and did not qualify them (006, the dry-run preview)."""
    stmt = (
        select(RecordConfirmation)
        .join(Scholarship, Scholarship.id == RecordConfirmation.scholarship_id)
        .where(
            Scholarship.verification_status == VerificationStatus.LISTED,
            RecordConfirmation.state == "not_qualified",
            RecordConfirmation.official_page_url.is_not(None),
        )
        .order_by(Scholarship.retrieved_at.asc(), Scholarship.id.asc())
        .limit(limit)
    )
    return list(db.execute(stmt).scalars().all())


def record_outcome(
    db: Session,
    scholarship_id: uuid.UUID,
    *,
    state: str,
    now: datetime,
    attempted: bool = False,
    last_reason: str | None = None,
    link_reason: str | None = None,
    retry_at: datetime | None = None,
    official_page_url: str | None | _Unset = UNSET,
    page_fingerprint: str | None | _Unset = UNSET,
    truncated: bool | _Unset = UNSET,
    deadline_kind: str | None | _Unset = UNSET,
    eligibility_grounded_count: int | _Unset = UNSET,
    page_set_fingerprint: str | None | _Unset = UNSET,
    pages_fetched: int | _Unset = UNSET,
    pages_skipped: int | _Unset = UNSET,
    confirmed: bool = False,
    base_minutes: int | None = None,
    cap_minutes: int | None = None,
) -> RecordConfirmation:
    """Record what one pass learned about one record. Does not commit (the caller does).

    `retry_at` (a time the gate or the provider gave) is used as is and does not raise the back-off level; otherwise a
    state that must be retried raises the level and waits `backoff_minutes(level, base, cap)`. `promoted` clears the
    retry and resets the level. Page facts left `UNSET` keep their stored value."""
    if state not in STATES:
        raise ValueError(f"unknown state: {state!r}")
    if last_reason is not None and last_reason not in REASONS:
        raise ValueError("last_reason must be a reason class")
    if link_reason is not None and link_reason not in LINK_REASONS:
        raise ValueError("link_reason must be a reason class")

    row = get_or_create(db, scholarship_id)
    row.state = state
    row.last_attempt_at = now
    if attempted:
        row.attempts += 1
    if official_page_url is not UNSET:
        row.official_page_url = official_page_url
    if page_fingerprint is not UNSET:
        row.page_fingerprint = page_fingerprint
    if page_set_fingerprint is not UNSET:
        row.page_set_fingerprint = page_set_fingerprint
    if pages_fetched is not UNSET:
        row.pages_fetched = pages_fetched
    if pages_skipped is not UNSET:
        row.pages_skipped = pages_skipped
    if truncated is not UNSET:
        row.truncated = bool(truncated)
    if deadline_kind is not UNSET:
        row.deadline_kind = deadline_kind
    if eligibility_grounded_count is not UNSET:
        row.eligibility_grounded_count = int(eligibility_grounded_count)

    if state == "promoted":
        row.last_reason = None
        row.link_reason = None
        row.next_attempt_at = None
        row.backoff_level = 0
        if confirmed:
            row.confirmed_at = now
        db.flush()
        return row

    row.last_reason = last_reason
    row.link_reason = link_reason
    if retry_at is not None:
        row.next_attempt_at = retry_at
    elif state in _RETRY_STATES:
        row.backoff_level += 1
        base = settings.confirm_backoff_base_minutes if base_minutes is None else base_minutes
        cap = settings.confirm_backoff_cap_minutes if cap_minutes is None else cap_minutes
        row.next_attempt_at = now + timedelta(minutes=backoff_minutes(row.backoff_level, base, cap))
    else:
        row.next_attempt_at = None
    db.flush()
    return row


def count_by_state(db: Session) -> dict[str, int]:
    rows = db.execute(select(RecordConfirmation.state, func.count()).group_by(RecordConfirmation.state)).all()
    return {state: count for state, count in rows}


def count_by_reason(db: Session) -> dict[str, int]:
    """Counts per reason class (the last reason and the link reason together); never a name, a URL or text."""
    counts: dict[str, int] = {}
    for column in (RecordConfirmation.last_reason, RecordConfirmation.link_reason):
        for reason, count in db.execute(select(column, func.count()).where(column.is_not(None)).group_by(column)).all():
            counts[reason] = counts.get(reason, 0) + count
    return counts
