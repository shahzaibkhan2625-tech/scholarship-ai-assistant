"""006 T638 (FR-PAGES-3, FR-PAGES-7): the repository of a record's page set. Real (rolled-back) database."""

import uuid
from datetime import datetime, timezone

import pytest

from app.data.repositories import record_page_repo, scholarship_repo
from app.models.scholarship import LifecycleStatus, Scholarship, VerificationStatus

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


def _record(session):
    return scholarship_repo.create(
        session,
        Scholarship(
            name=f"Pages {uuid.uuid4().hex[:8]}", official_scholarship_url="https://pages.example.test",
            lifecycle_status=LifecycleStatus.UNVERIFIED, verification_status=VerificationStatus.LISTED,
        ),
    )


def _page(url, role, position, outcome="fetched", **kw):
    return record_page_repo.PageRow(url=url, role=role, position=position, outcome=outcome, **kw)


def test_a_set_is_read_back_in_position_order(session):
    record = _record(session)
    record_page_repo.replace_set(session, record.id, [
        _page("https://a.example.test/x/apply", "apply", 2),
        _page("https://a.example.test/x/", "intro", 0, fingerprint="f" * 64, fetched_at=NOW),
        _page("https://a.example.test/x/eligibility", "eligibility", 1, truncated=True),
    ])
    session.commit()
    rows = record_page_repo.list_for(session, record.id)
    assert [(r.position, r.role) for r in rows] == [(0, "intro"), (1, "eligibility"), (2, "apply")]
    assert rows[0].fingerprint == "f" * 64 and rows[0].fetched_at == NOW and rows[0].truncated is False
    assert rows[1].truncated is True and rows[2].fingerprint is None


def test_replacing_a_set_removes_the_old_pages_in_the_same_transaction(session):
    record = _record(session)
    record_page_repo.replace_set(session, record.id, [_page("https://a.example.test/1", "intro", 0),
                                                      _page("https://a.example.test/2", "apply", 1)])
    session.commit()
    # the same URL again must not trip the unique constraint: delete first, then insert
    record_page_repo.replace_set(session, record.id, [_page("https://a.example.test/1", "intro", 0),
                                                      _page("https://a.example.test/3", "funding", 1)])
    session.commit()
    assert [r.url for r in record_page_repo.list_for(session, record.id)] == [
        "https://a.example.test/1", "https://a.example.test/3",
    ]


def test_a_rolled_back_replacement_keeps_the_old_set(session):
    record = _record(session)
    record_page_repo.replace_set(session, record.id, [_page("https://a.example.test/old", "intro", 0)])
    session.commit()
    record_page_repo.replace_set(session, record.id, [_page("https://a.example.test/new", "intro", 0)])
    session.rollback()
    assert [r.url for r in record_page_repo.list_for(session, record.id)] == ["https://a.example.test/old"]


@pytest.mark.parametrize("outcome", ["fetched", "fetch_failed", "robots_blocked", "skipped_cap", "skipped_size", "not_included"])
def test_every_documented_outcome_is_accepted(session, outcome):
    record = _record(session)
    record_page_repo.replace_set(session, record.id, [_page("https://a.example.test/p", "apply", 0, outcome)])
    session.commit()
    assert [r.outcome for r in record_page_repo.list_for(session, record.id)] == [outcome]


@pytest.mark.parametrize("bad", [{"outcome": "exploded"}, {"role": "gallery"}])
def test_an_unknown_outcome_or_role_is_refused_before_anything_is_deleted(session, bad):
    record = _record(session)
    record_page_repo.replace_set(session, record.id, [_page("https://a.example.test/old", "intro", 0)])
    session.commit()
    values = {"url": "https://a.example.test/p", "role": "apply", "position": 0, "outcome": "fetched", **bad}
    with pytest.raises(ValueError):
        record_page_repo.replace_set(session, record.id, [record_page_repo.PageRow(**values)])
    assert [r.url for r in record_page_repo.list_for(session, record.id)] == ["https://a.example.test/old"]


def test_lookup_by_url_returns_every_record_that_holds_it(session):
    first, second, third = _record(session), _record(session), _record(session)
    shared = f"https://a.example.test/{uuid.uuid4().hex}"
    for record, url in ((first, shared), (second, shared), (third, shared + "/other")):
        record_page_repo.replace_set(session, record.id, [_page(url, "eligibility", 1)])
    session.commit()
    assert set(record_page_repo.records_with_url(session, shared)) == {first.id, second.id}
    assert record_page_repo.records_with_url(session, "https://a.example.test/nowhere") == []


def test_a_record_without_a_set_has_an_empty_list(session):
    assert record_page_repo.list_for(session, _record(session).id) == []
