"""004 T500 (FR-VERIFY-2, FR-VERIFY-7, ADR-0009 amendment): a re-sighting makes a record `listed`, never `verified`.

Repository level: `mark_confirmed_by_monitoring` keeps its name and shape but sets `listed`, only where the status is
`unverified`. Pure level: the lifecycle table, tried over every combination, never yields lifecycle `verified` unless
`verification_status` is `verified`, a re-sighted `newly_discovered` record exits to `unverified`, and a
(`listed`, `updated`) record stays `updated`. Real (rolled-back) DB for the repository tests."""

import itertools
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.data.repositories import scholarship_repo
from app.models.scholarship import LifecycleStatus as LS
from app.models.scholarship import Scholarship
from app.models.scholarship import VerificationStatus as VS
from app.services.lifecycle import FetchOutcome, ListedState, evaluate_fetch_outcome, evaluate_freshness

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


def _row(session, label, status, lifecycle=LS.NEWLY_DISCOVERED):
    row = Scholarship(
        name=f"Mark {label} {uuid.uuid4().hex[:6]}", official_scholarship_url="https://x.example.com",
        verification_status=status, lifecycle_status=lifecycle,
    )
    session.add(row)
    session.commit()
    return row


def test_mark_confirmed_sets_listed_only_where_unverified_and_returns_the_changed_count(session):
    rows = {
        "unv": _row(session, "unv", VS.UNVERIFIED),
        "unv2": _row(session, "unv2", VS.UNVERIFIED),
        "ver": _row(session, "ver", VS.VERIFIED, LS.VERIFIED),
        "lis": _row(session, "lis", VS.LISTED, LS.UNVERIFIED),
        "con": _row(session, "con", VS.CONFLICTING, LS.UNVERIFIED),
        "not": _row(session, "not", VS.UNVERIFIED),
    }
    ids = [rows[k].id for k in ("unv", "unv2", "ver", "lis", "con")]
    assert scholarship_repo.mark_confirmed_by_monitoring(session, ids) == 2  # unv and unv2 only
    assert scholarship_repo.mark_confirmed_by_monitoring(session, []) == 0
    assert scholarship_repo.mark_confirmed_by_monitoring(session, ids) == 0  # idempotent: nothing is unverified now
    for row in rows.values():
        session.refresh(row)
    assert rows["unv"].verification_status == VS.LISTED and rows["unv2"].verification_status == VS.LISTED
    assert rows["ver"].verification_status == VS.VERIFIED  # a verified record is never downgraded by a re-sighting
    assert rows["lis"].verification_status == VS.LISTED
    assert rows["con"].verification_status == VS.CONFLICTING
    assert rows["not"].verification_status == VS.UNVERIFIED  # not in the given ids


def test_mark_confirmed_never_produces_verified(session):
    row = _row(session, "x", VS.UNVERIFIED)
    scholarship_repo.mark_confirmed_by_monitoring(session, [row.id])
    session.refresh(row)
    assert row.verification_status != VS.VERIFIED


def _sch(lifecycle, verification):
    return SimpleNamespace(lifecycle_status=lifecycle, verification_status=verification, last_verified_at=NOW - timedelta(days=1))


def test_a_re_sighted_newly_discovered_listed_record_exits_to_unverified_not_verified():
    outcome = FetchOutcome(fetch_succeeded=True, extraction_grounded=True, listed_state=ListedState.OPEN)
    assert evaluate_fetch_outcome(_sch(LS.NEWLY_DISCOVERED, VS.LISTED), outcome) == LS.UNVERIFIED
    for lifecycle in (LS.STALE, LS.SOURCE_UNAVAILABLE):  # the other exits on an open sighting
        assert evaluate_fetch_outcome(_sch(lifecycle, VS.LISTED), outcome) == LS.UNVERIFIED


def test_a_listed_updated_record_stays_updated_on_a_re_sighting():
    outcome = FetchOutcome(fetch_succeeded=True, extraction_grounded=True, listed_state=ListedState.OPEN)
    assert evaluate_fetch_outcome(_sch(LS.UPDATED, VS.LISTED), outcome) is None


def test_a_verified_record_keeps_the_existing_exits():
    outcome = FetchOutcome(fetch_succeeded=True, extraction_grounded=True, listed_state=ListedState.OPEN)
    assert evaluate_fetch_outcome(_sch(LS.NEWLY_DISCOVERED, VS.VERIFIED), outcome) == LS.VERIFIED
    assert evaluate_fetch_outcome(_sch(LS.UNVERIFIED, VS.VERIFIED), outcome) == LS.VERIFIED


def test_no_lifecycle_rule_yields_verified_unless_the_status_is_verified():
    """Property test over every lifecycle state, verification status and outcome the evaluators accept."""
    outcomes = [
        FetchOutcome(fetch_succeeded=ok, retries_exhausted=exhausted, extraction_grounded=grounded, listed_state=listed)
        for ok, exhausted, grounded, listed in itertools.product(
            (True, False), (True, False), (True, False), (None, *ListedState)
        )
    ]
    checked = 0
    for lifecycle, verification, outcome in itertools.product(LS, VS, outcomes):
        target = evaluate_fetch_outcome(_sch(lifecycle, verification), outcome)
        checked += 1
        if target == LS.VERIFIED:
            assert verification == VS.VERIFIED, (lifecycle, verification, outcome)
    source = SimpleNamespace(freshness_window_days=30)
    for lifecycle, verification in itertools.product(LS, VS):
        assert evaluate_freshness(_sch(lifecycle, verification), source, NOW + timedelta(days=400)) != LS.VERIFIED
    assert checked == len(LS) * len(VS) * len(outcomes) > 1000
