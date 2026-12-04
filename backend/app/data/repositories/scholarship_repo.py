import uuid
from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.models.scholarship import LifecycleStatus, Scholarship, ScholarshipField, VerificationStatus
from app.models.source import ScholarshipSource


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
