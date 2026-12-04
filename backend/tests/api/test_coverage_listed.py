"""004 T502 (FR-VERIFY-6, SC-004): `GET /coverage` reports verified and listed opportunities as two separate integers.

Real (rolled-back) DB shared with other rows, so every count is a DELTA against a baseline taken first. Closed and
expired records are excluded from both numbers; the two are never summed; completeness is never claimed."""

import uuid

import pytest

from app.data.repositories import scholarship_repo
from app.models.scholarship import LifecycleStatus, Scholarship, VerificationStatus


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


def _make(session, verification, lifecycle):
    return scholarship_repo.create(
        session,
        Scholarship(
            name=f"Cov4 {uuid.uuid4().hex[:8]}", official_scholarship_url=f"https://cov4.example.test/{uuid.uuid4().hex}",
            verification_status=verification, lifecycle_status=lifecycle,
        ),
    )


def _get(user):
    response = user["client"].get("/coverage", headers=user["headers"])
    assert response.status_code == 200
    return response.json()


def test_coverage_returns_two_separate_integers(authed_user):
    body = _get(authed_user)
    assert isinstance(body["verified_opportunities_count"], int)
    assert isinstance(body["listed_opportunities_count"], int)  # new; optional for old clients, always present here
    assert body["claims_complete_coverage"] is False


def test_verified_and_listed_are_counted_apart_and_never_summed(authed_user, session):
    before = _get(authed_user)
    _make(session, VerificationStatus.VERIFIED, LifecycleStatus.VERIFIED)
    _make(session, VerificationStatus.LISTED, LifecycleStatus.UNVERIFIED)
    _make(session, VerificationStatus.LISTED, LifecycleStatus.UPDATED)
    _make(session, VerificationStatus.LISTED, LifecycleStatus.NEWLY_DISCOVERED)
    _make(session, VerificationStatus.UNVERIFIED, LifecycleStatus.NEWLY_DISCOVERED)  # counted in neither
    _make(session, VerificationStatus.CONFLICTING, LifecycleStatus.UNVERIFIED)  # counted in neither
    after = _get(authed_user)

    assert after["verified_opportunities_count"] - before["verified_opportunities_count"] == 1
    assert after["listed_opportunities_count"] - before["listed_opportunities_count"] == 3
    assert after["claims_complete_coverage"] is False


def test_closed_and_expired_records_are_excluded_from_both_numbers(authed_user, session):
    before = _get(authed_user)
    for lifecycle in (LifecycleStatus.CLOSED, LifecycleStatus.EXPIRED):
        _make(session, VerificationStatus.VERIFIED, lifecycle)
        _make(session, VerificationStatus.LISTED, lifecycle)
    after = _get(authed_user)
    assert after["verified_opportunities_count"] == before["verified_opportunities_count"]
    assert after["listed_opportunities_count"] == before["listed_opportunities_count"]


def test_the_repository_counts_match_the_route(authed_user, session):
    _make(session, VerificationStatus.LISTED, LifecycleStatus.UNVERIFIED)
    body = _get(authed_user)
    assert scholarship_repo.count_listed_opportunities(session) == body["listed_opportunities_count"]
    assert scholarship_repo.count_verified_opportunities(session) == body["verified_opportunities_count"]
