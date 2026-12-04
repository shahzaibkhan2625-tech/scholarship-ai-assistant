import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.hosts import normalize_host
from app.models.funding import FundingDetails
from app.models.record_confirmation import RecordConfirmation
from app.models.requirement import Requirement, RequirementCategory
from app.models.scholarship import LifecycleStatus, Scholarship, ScholarshipField, VerificationStatus
from app.models.source import ScholarshipSource, SourceRegistry, SourceStatus

if TYPE_CHECKING:  # the grounded facts are duck-typed here: the repository stays free of service imports
    from app.services.fact_grounding import GroundedPage


def get_by_id(db: Session, scholarship_id: uuid.UUID) -> Scholarship | None:
    stmt = (
        select(Scholarship)
        .where(Scholarship.id == scholarship_id)
        .options(selectinload(Scholarship.requirements), selectinload(Scholarship.funding_details))
    )
    return db.execute(stmt).scalar_one_or_none()


def get_by_official_url(db: Session, url: str) -> Scholarship | None:
    stmt = (
        select(Scholarship)
        .where(Scholarship.official_scholarship_url == url)
        .options(selectinload(Scholarship.requirements), selectinload(Scholarship.funding_details))
    )
    return db.execute(stmt).scalar_one_or_none()


def create(db: Session, scholarship: Scholarship) -> Scholarship:
    db.add(scholarship)
    db.commit()
    db.refresh(scholarship)
    return scholarship


def list_all(db: Session) -> list[Scholarship]:
    stmt = select(Scholarship).options(
        selectinload(Scholarship.requirements), selectinload(Scholarship.funding_details)
    )
    return list(db.execute(stmt).scalars().all())


def find_by_name(db: Session, name: str) -> list[Scholarship]:
    """Case/whitespace-normalized exact-name lookup — the DB-backed half of
    `dedup`'s deterministic (name+university+intake) key match (T087 fix):
    without this, two independent `run_ingestion` calls for the same
    scholarship (e.g. two discovery query-plan steps hitting different
    sources) would never see each other's already-persisted row."""
    normalized = name.strip().lower()
    if not normalized:
        return []
    stmt = select(Scholarship).where(func.lower(Scholarship.name) == normalized)
    return list(db.execute(stmt).scalars().all())


def get_field_rows(db: Session, scholarship_id: uuid.UUID) -> list[ScholarshipField]:
    stmt = select(ScholarshipField).where(ScholarshipField.scholarship_id == scholarship_id)
    return list(db.execute(stmt).scalars().all())


def list_for_source(db: Session, source_id: uuid.UUID) -> list[Scholarship]:
    """Every scholarship linked to `source_id` via `scholarship_sources`
    (002 monitoring scope: never the whole table). `distinct` because the
    ingestion merge path can add more than one provenance row per pair."""
    stmt = (
        select(Scholarship)
        .join(ScholarshipSource, ScholarshipSource.scholarship_id == Scholarship.id)
        .where(ScholarshipSource.source_id == source_id)
        .distinct()
    )
    return list(db.execute(stmt).scalars().all())


def mark_seen_verified(db: Session, scholarship_ids: Iterable[uuid.UUID], now: datetime) -> int:
    """002 D4: refresh `last_verified_at` to `now` for scholarships grounded-
    and-seen in a successful monitoring fetch. Touches nothing else."""
    ids = list(scholarship_ids)
    if not ids:
        return 0
    result = db.execute(
        update(Scholarship)
        .where(Scholarship.id.in_(ids))
        .values(last_verified_at=now)
        .execution_options(synchronize_session="fetch")
    )
    db.commit()
    return result.rowcount or 0


def mark_confirmed_by_monitoring(db: Session, scholarship_ids: Iterable[uuid.UUID]) -> int:
    """002 US5 G1 / ADR-0009 as amended by 004 (ADR-0013 decision 5, ADR-0017): a matched, grounded, open
    listing item from an approved registry source is a re-sighting, not a confirmation against the record's own page.
    Sets `verification_status = LISTED` ("named on an approved registry listing; details not confirmed") for the given
    ids, only where it is currently UNVERIFIED: never `verified` (that is `promote_to_verified`, in the confirmation
    step), never touching CONFLICTING, LISTED or VERIFIED rows. Returns rows actually changed."""
    ids = list(scholarship_ids)
    if not ids:
        return 0
    result = db.execute(
        update(Scholarship)
        .where(Scholarship.id.in_(ids), Scholarship.verification_status == VerificationStatus.UNVERIFIED)
        .values(verification_status=VerificationStatus.LISTED)
        .execution_options(synchronize_session="fetch")
    )
    db.commit()
    return result.rowcount or 0


def get_verification_statuses(db: Session, scholarship_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, VerificationStatus]:
    """`{id: verification_status}` for the given scholarships (one query). Unknown ids are absent."""
    ids = list(set(scholarship_ids))
    if not ids:
        return {}
    rows = db.execute(select(Scholarship.id, Scholarship.verification_status).where(Scholarship.id.in_(ids))).all()
    return {row[0]: row[1] for row in rows}


def count_verified_opportunities(db: Session) -> int:
    """`verification_status == verified`, excluding closed/expired records (002 US4)."""
    stmt = (
        select(func.count())
        .select_from(Scholarship)
        .where(
            Scholarship.verification_status == VerificationStatus.VERIFIED,
            Scholarship.lifecycle_status.not_in([LifecycleStatus.CLOSED, LifecycleStatus.EXPIRED]),
        )
    )
    return db.execute(stmt).scalar_one()


def count_listed_opportunities(db: Session) -> int:
    """`verification_status == listed`, excluding closed/expired records (004; counted apart from verified, never summed with it)."""
    stmt = (
        select(func.count())
        .select_from(Scholarship)
        .where(
            Scholarship.verification_status == VerificationStatus.LISTED,
            Scholarship.lifecycle_status.not_in([LifecycleStatus.CLOSED, LifecycleStatus.EXPIRED]),
        )
    )
    return db.execute(stmt).scalar_one()


# --- 004: the official-page confirmation step (ADR-0013, ADR-0017) ---------------------------------------------------------


@dataclass(frozen=True)
class PromotionResult:
    promoted: bool
    reason: str | None = None  # a reason class when refused: no_official_page, source_not_approved, page_truncated, ...


_APPROVED_SOURCE_STATUSES = (SourceStatus.ACTIVE, SourceStatus.FAILING)  # `failing` is approved-but-degraded (ADR-0008)
_NON_DATE_DEADLINE_STATES = ("rolling", "not_applicable")


def _field(db: Session, scholarship_id: uuid.UUID, key: str) -> ScholarshipField | None:
    stmt = select(ScholarshipField).where(ScholarshipField.scholarship_id == scholarship_id, ScholarshipField.key == key)
    return db.execute(stmt).scalars().first()


def _page_is_from_an_approved_source(db: Session, scholarship_id: uuid.UUID, page_url: str) -> bool:
    """The page is on the registered host of a registry-approved source the record is linked to (Principle IV)."""
    page_host = normalize_host(urlparse(page_url).netloc)
    if not page_host:
        return False
    stmt = (
        select(SourceRegistry.domain)
        .join(ScholarshipSource, ScholarshipSource.source_id == SourceRegistry.id)
        .where(ScholarshipSource.scholarship_id == scholarship_id, SourceRegistry.status.in_(_APPROVED_SOURCE_STATUSES))
    )
    return any(normalize_host(domain) == page_host for domain in db.execute(stmt).scalars().all())


def _deadline_qualifies(db: Session, scholarship: Scholarship, row: RecordConfirmation) -> bool:
    """ADR-0013 decision 1: a known date, or an explicit non-date state, each with its grounded quote. Unknown does not."""
    kind = row.deadline_kind
    if kind == "date":
        field = _field(db, scholarship.id, "deadline")
        return (
            scholarship.deadline is not None
            and field is not None
            and bool((field.evidence_snippet or "").strip())
            and field.value == scholarship.deadline.isoformat()
        )
    if kind in _NON_DATE_DEADLINE_STATES:
        field = _field(db, scholarship.id, "deadline_state")
        return field is not None and field.value == kind and bool((field.evidence_snippet or "").strip())
    return False


def _grounded_eligibility_count(db: Session, scholarship_id: uuid.UUID) -> int:
    """Stored requirements that carry eligibility: a category other than `other`, status known, a stored quote."""
    stmt = select(func.count()).select_from(Requirement).where(
        Requirement.scholarship_id == scholarship_id,
        Requirement.category != RequirementCategory.OTHER,
        Requirement.value_status == "known",
        Requirement.evidence_snippet.is_not(None),
        func.length(func.trim(Requirement.evidence_snippet)) > 0,
    )
    return db.execute(stmt).scalar_one()


def promote_to_verified(db: Session, scholarship_id: uuid.UUID, *, now: datetime) -> PromotionResult:
    """The ONE writer of `verified` (ADR-0017 decision 5). Re-checks ADR-0013 decision 1 from STORED data and refuses,
    changing nothing, unless: the page was fetched from a registry-approved source; the deadline is a known date or a
    grounded non-date state; at least one grounded eligibility requirement is stored (recounted from the rows, not
    trusted from the counter); the page was not truncated; the record is not `conflicting`.

    On success: status `verified`, `official_scholarship_url` becomes the found page (OQ-2), `last_verified_at` is `now`,
    and lifecycle `unverified` / `newly_discovered` becomes `verified` while `updated` (and every other state) is left
    as it is (ADR-0009 decision 4). Commits."""
    scholarship = db.get(Scholarship, scholarship_id)
    row = db.get(RecordConfirmation, scholarship_id)
    if scholarship is None or row is None or not row.official_page_url:
        return PromotionResult(False, "no_official_page")
    if scholarship.verification_status == VerificationStatus.VERIFIED:
        return PromotionResult(False, "already_verified")
    if scholarship.verification_status == VerificationStatus.CONFLICTING:
        return PromotionResult(False, "record_conflicting")
    if not _page_is_from_an_approved_source(db, scholarship_id, row.official_page_url):
        return PromotionResult(False, "source_not_approved")
    if row.truncated:
        return PromotionResult(False, "page_truncated")
    if not _deadline_qualifies(db, scholarship, row):
        return PromotionResult(False, "no_deadline")
    if _grounded_eligibility_count(db, scholarship_id) < 1:
        return PromotionResult(False, "no_eligibility")

    scholarship.verification_status = VerificationStatus.VERIFIED
    scholarship.official_scholarship_url = row.official_page_url
    scholarship.last_verified_at = now
    if scholarship.lifecycle_status in (LifecycleStatus.UNVERIFIED, LifecycleStatus.NEWLY_DISCOVERED):
        scholarship.lifecycle_status = LifecycleStatus.VERIFIED
    row.state = "promoted"
    row.confirmed_at = now
    row.last_reason = None
    row.link_reason = None
    row.next_attempt_at = None
    row.backoff_level = 0
    db.commit()
    return PromotionResult(True)


def evidence_entries(db: Session, scholarship: Scholarship) -> list[dict]:
    """The facts of a record that carry a grounded snippet (FR-VERIFY-9), each with its source page: the scalar facts in
    `scholarship_fields`, then the requirements, then the funding. Snippets are the stored verbatim quotes (at most 300
    characters). A record with no confirmed fact returns `[]`."""
    row = db.get(RecordConfirmation, scholarship.id)
    source_url = row.official_page_url if row is not None else None
    entries: list[dict] = []
    for field in db.execute(
        select(ScholarshipField).where(ScholarshipField.scholarship_id == scholarship.id).order_by(ScholarshipField.key)
    ).scalars():
        if field.evidence_snippet and field.key in ("deadline", "deadline_state"):
            entries.append({"fact": field.key, "value_status": field.value_status, "snippet": field.evidence_snippet, "source_url": source_url})
    for requirement in db.execute(
        select(Requirement).where(Requirement.scholarship_id == scholarship.id).order_by(Requirement.key)
    ).scalars():
        if requirement.evidence_snippet:
            entries.append({"fact": f"requirement:{requirement.key}", "value_status": requirement.value_status, "snippet": requirement.evidence_snippet, "source_url": source_url})
    funding = db.execute(select(FundingDetails).where(FundingDetails.scholarship_id == scholarship.id)).scalars().first()
    if funding is not None and funding.evidence_snippet:
        entries.append({"fact": "funding", "value_status": funding.value_status, "snippet": funding.evidence_snippet, "source_url": source_url})
    return entries


def deadline_state(db: Session, scholarship: Scholarship) -> str:
    """`date`, `rolling`, `not_applicable` or `unknown`, from the STORED grounded facts (the same rule `promote_to_verified`
    applies): a date needs its stored quote, a non-date state needs its own."""
    state = _field(db, scholarship.id, "deadline_state")
    if state is not None and state.value in _NON_DATE_DEADLINE_STATES and (state.evidence_snippet or "").strip():
        return str(state.value)
    date_field = _field(db, scholarship.id, "deadline")
    if scholarship.deadline is not None and date_field is not None and (date_field.evidence_snippet or "").strip():
        return "date"
    return "unknown"


def _upsert_field(
    db: Session, scholarship: Scholarship, key: str, value, value_status: str, snippet: str | None,
    source_id: uuid.UUID | None, now: datetime,
) -> None:
    field = _field(db, scholarship.id, key)
    if field is None:
        field = ScholarshipField(scholarship_id=scholarship.id, key=key)
        db.add(field)
    field.value = value
    field.value_status = value_status
    field.confidence = "verified"  # grounded: its quote was re-found in the fetched page (ADR-0017 decision 3)
    field.source_id = source_id
    field.evidence_snippet = snippet
    field.last_verified_at = now


def store_confirmed_facts(
    db: Session, scholarship_id: uuid.UUID, grounded: "GroundedPage", *, source_id: uuid.UUID | None, now: datetime
) -> None:
    """Write the GROUNDED facts of one official page, each with its evidence snippet (FR-VERIFY-9). An ungrounded fact is
    never written, so a known value is never replaced by an unknown one; a grounded requirement replaces a stored one of
    the same key, because a stored value without a quote came from a listing or a model label. Sets `last_verified_at`.
    Commits once at the end: an exception before that leaves the record untouched (the caller rolls back)."""
    scholarship = db.get(Scholarship, scholarship_id)
    if scholarship is None:
        return

    if grounded.deadline_kind == "date" and grounded.deadline is not None:
        scholarship.deadline = grounded.deadline
        _upsert_field(db, scholarship, "deadline", grounded.deadline.isoformat(), "known", grounded.deadline_snippet, source_id, now)
        stale = _field(db, scholarship_id, "deadline_state")
        if stale is not None:
            db.delete(stale)
    elif grounded.deadline_kind in _NON_DATE_DEADLINE_STATES:
        status = "known" if grounded.deadline_kind == "rolling" else "not_applicable"
        _upsert_field(db, scholarship, "deadline_state", grounded.deadline_kind, status, grounded.deadline_snippet, source_id, now)

    existing = {r.key: r for r in db.execute(select(Requirement).where(Requirement.scholarship_id == scholarship_id)).scalars()}
    for fact in grounded.requirements:
        if not fact.grounded:
            continue
        try:
            category = RequirementCategory(fact.category)
        except ValueError:
            category = RequirementCategory.OTHER
        row = existing.get(fact.key)
        if row is None:
            row = Requirement(scholarship_id=scholarship_id, key=fact.key)
            db.add(row)
            existing[fact.key] = row
        row.category = category
        row.value = fact.value
        row.mandatory = fact.mandatory
        row.value_status = "known"
        row.confidence = "verified"
        row.evidence_snippet = fact.snippet

    if grounded.funding is not None:
        funding = db.execute(select(FundingDetails).where(FundingDetails.scholarship_id == scholarship_id)).scalars().first()
        if funding is None:
            funding = FundingDetails(scholarship_id=scholarship_id, value_status="known", confidence="verified")
            db.add(funding)
        for name, value in grounded.funding.fields.items():
            setattr(funding, name, value)
        funding.value_status = "known"
        funding.confidence = "verified"
        funding.evidence_snippet = grounded.funding.snippet

    scholarship.last_verified_at = now
    db.commit()
