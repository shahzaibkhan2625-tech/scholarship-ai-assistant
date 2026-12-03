"""004 T481 (FR-SRC-1; audit P4-SR-4): `record_or_bump_candidate_source` compares hosts the same way everywhere.

The detector hands the repository a `domain` with `www.` removed while the stored candidate `url` keeps it, and
registry domains keep `www.`. Before this fix a `www.` link created a new pending row on every sighting (1, 1, 1 rows),
and a candidate for a registered `www.` source was proposed anyway. Real (rolled-back) DB, mirrors
`tests/sources/test_candidate_source_discovery.py`."""

import uuid

import pytest

from app.data.repositories import source_repo
from app.models.source import CandidateSource, CandidateSourceStatus, SourceRegistry
from app.schemas.source import SourceRegistryCreate


@pytest.fixture
def db(db_session_factory):
    session = db_session_factory()
    created_sources: list[uuid.UUID] = []
    host = f"cand-{uuid.uuid4().hex[:12]}.example.org"
    try:
        yield session, created_sources, host
    finally:
        for row in session.query(CandidateSource).filter(CandidateSource.url.like(f"%{host}%")).all():
            session.delete(row)
        for source_id in created_sources:
            row = session.get(SourceRegistry, source_id)
            if row is not None:
                session.delete(row)
        session.commit()
        session.close()


def _record(session, host: str, url: str):
    # `domain` is what the detector produces: the host with `www.` removed
    return source_repo.record_or_bump_candidate_source(
        session, domain=host, url=url, discovered_from="https://other.example.com/list", matched_keyword="scholarship"
    )


def _rows(session, host: str) -> list[CandidateSource]:
    session.expire_all()
    return [c for c in source_repo.list_candidate_sources(session, status=None) if host in c.url]


def test_the_same_www_link_recorded_three_times_is_one_pending_row_bumped_twice(db):
    session, _, host = db
    first = _record(session, host, f"https://www.{host}/apply")
    second = _record(session, host, f"https://www.{host}/apply")
    third = _record(session, host, f"https://www.{host}/apply")

    assert first is not None and second is not None and third is not None
    assert first.id == second.id == third.id  # today: three different rows (1, 1, 1 created)
    [row] = _rows(session, host)
    assert row.status == CandidateSourceStatus.PENDING
    assert row.signals["seen_count"] == 3


def test_a_non_www_link_behaves_as_before(db):
    session, _, host = db
    ids = {_record(session, host, f"https://{host}/apply").id for _ in range(3)}
    assert len(ids) == 1
    [row] = _rows(session, host)
    assert row.signals["seen_count"] == 3


def test_the_www_and_non_www_forms_of_one_site_are_one_candidate(db):
    session, _, host = db
    a = _record(session, host, f"https://www.{host}/apply")
    b = _record(session, host, f"https://{host}/apply/2")
    assert a.id == b.id
    assert len(_rows(session, host)) == 1


def test_a_rejected_www_candidate_is_never_resurrected(db):
    session, _, host = db
    row = _record(session, host, f"https://www.{host}/apply")
    row.status = CandidateSourceStatus.REJECTED
    session.commit()

    assert _record(session, host, f"https://www.{host}/apply") is None
    [only] = _rows(session, host)
    assert only.status == CandidateSourceStatus.REJECTED


def test_an_approved_www_candidate_is_never_resurrected(db):
    session, _, host = db
    row = _record(session, host, f"https://www.{host}/apply")
    row.status = CandidateSourceStatus.APPROVED
    session.commit()

    assert _record(session, host, f"https://{host}/apply") is None
    assert [c.status for c in _rows(session, host)] == [CandidateSourceStatus.APPROVED]


def test_the_stored_url_keeps_its_original_spelling(db):
    session, _, host = db
    row = _record(session, host, f"https://WWW.{host}/Apply?Ref=1")
    assert row.url == f"https://WWW.{host}/Apply?Ref=1"


def test_a_domain_the_registry_knows_with_www_is_not_proposed(db):
    session, created_sources, host = db
    source = source_repo.upsert_source_by_domain(
        session,
        SourceRegistryCreate(
            name="Registered www source", source_type="gov", official_status="official",
            domain=f"www.{host}", access_method="web", reliability_level="high",
        ),
    )
    session.commit()
    created_sources.append(source.id)

    assert _record(session, host, f"https://{host}/apply") is None  # the registry has it as www.<host>
    assert _record(session, host, f"https://www.{host}/apply") is None
    assert _rows(session, host) == []
