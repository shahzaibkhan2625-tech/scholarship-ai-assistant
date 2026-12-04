"""004 T526 (FR-VERIFY-3, research R-09, data-model.md `record_confirmation`): the per-record state repository.

SQL only. Real (rolled-back) DB, with the Batch 2 revision applied. Rows are created lazily; the due list is the `listed`
records, oldest `next_attempt_at` first; `attempts` counts only requests that reached the provider; back-off reuses
003's `cadence.backoff_minutes`; only reason CLASSES are accepted, never free text."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.data.repositories import record_confirmation_repo as repo
from app.data.repositories import scholarship_repo
from app.models.record_confirmation import RecordConfirmation
from app.models.scholarship import LifecycleStatus, Scholarship, VerificationStatus

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


def _record(session, status=VerificationStatus.LISTED, lifecycle=LifecycleStatus.UNVERIFIED, **kw) -> Scholarship:
    return scholarship_repo.create(
        session,
        Scholarship(
            name=f"Conf {uuid.uuid4().hex[:8]}", official_scholarship_url="https://www.example.org",
            verification_status=status, lifecycle_status=lifecycle, **kw,
        ),
    )


def _outcome(session, record, **kw):
    kw.setdefault("now", NOW)
    kw.setdefault("base_minutes", 60)
    kw.setdefault("cap_minutes", 240)
    row = repo.record_outcome(session, record.id, **kw)
    session.commit()
    return row


# -- lazy creation ---------------------------------------------------------------------------------------------------------


def test_a_row_is_created_lazily_with_the_documented_defaults(session):
    record = _record(session)
    assert repo.get(session, record.id) is None
    row = repo.get_or_create(session, record.id)
    session.commit()
    assert (row.state, row.attempts, row.backoff_level, row.truncated, row.eligibility_grounded_count) == ("pending", 0, 0, False, 0)
    assert row.next_attempt_at is None and row.official_page_url is None and row.confirmed_at is None
    assert repo.get_or_create(session, record.id).scholarship_id == record.id  # a second call returns the same row
    assert session.query(RecordConfirmation).filter_by(scholarship_id=record.id).count() == 1


def test_deleting_a_scholarship_deletes_its_confirmation_row(session):
    record = _record(session)
    repo.get_or_create(session, record.id)
    session.commit()
    session.delete(record)
    session.commit()
    assert repo.get(session, record.id) is None


# -- the due list ----------------------------------------------------------------------------------------------------------


def test_the_due_list_is_the_listed_records_only(session):
    listed = _record(session)
    for status in (VerificationStatus.UNVERIFIED, VerificationStatus.VERIFIED, VerificationStatus.CONFLICTING):
        _record(session, status)
    due = repo.list_due(session, NOW, 1000)
    assert listed.id in due
    assert all(session.get(Scholarship, i).verification_status == VerificationStatus.LISTED for i in due)


def test_records_without_a_row_come_first_then_the_oldest_next_attempt_at(session):
    fresh = _record(session)
    old = _record(session)
    newer = _record(session)
    _outcome(session, old, state="not_found", link_reason="no_detail_link", retry_at=NOW - timedelta(hours=5))
    _outcome(session, newer, state="not_found", link_reason="no_detail_link", retry_at=NOW - timedelta(hours=1))
    mine = [i for i in repo.list_due(session, NOW, 1000) if i in {fresh.id, old.id, newer.id}]
    assert mine == [fresh.id, old.id, newer.id]


def test_a_record_whose_next_attempt_is_in_the_future_is_not_due_until_then(session):
    record = _record(session)
    _outcome(session, record, state="fetch_failed", last_reason="fetch_error")
    assert record.id not in repo.list_due(session, NOW, 1000)
    assert record.id not in repo.list_due(session, NOW + timedelta(minutes=59), 1000)
    assert record.id in repo.list_due(session, NOW + timedelta(minutes=60), 1000)


def test_a_promoted_record_is_not_due_and_the_limit_is_honoured(session):
    promoted = _record(session)
    _outcome(session, promoted, state="promoted", confirmed=True)
    records = [_record(session) for _ in range(5)]
    due = repo.list_due(session, NOW, 3)
    assert len(due) == 3 and promoted.id not in due
    assert set(due) <= {r.id for r in records} | set(repo.list_due(session, NOW, 1000))


# -- outcomes: attempts, back-off, retry time -------------------------------------------------------------------------------


def test_attempts_count_only_requests_that_reached_the_provider(session):
    record = _record(session)
    _outcome(session, record, state="not_found", link_reason="no_detail_link")
    _outcome(session, record, state="fetch_failed", last_reason="fetch_error")
    _outcome(session, record, state="deferred", last_reason="gate_deferred", retry_at=NOW + timedelta(hours=2))
    assert repo.get(session, record.id).attempts == 0
    _outcome(session, record, state="not_qualified", last_reason="no_deadline", attempted=True)
    _outcome(session, record, state="fetch_failed", last_reason="provider_error", attempted=True)
    assert repo.get(session, record.id).attempts == 2


def test_back_off_doubles_from_the_base_and_stops_at_the_cap(session):
    record = _record(session)
    delays = []
    for _ in range(5):
        row = _outcome(session, record, state="fetch_failed", last_reason="fetch_error")
        delays.append(row.next_attempt_at - NOW)
    assert delays == [timedelta(minutes=m) for m in (60, 120, 240, 240, 240)]  # base 60, cap 240
    assert row.backoff_level == 5


def test_the_configured_base_and_cap_are_the_defaults_when_not_passed(session):
    record = _record(session)
    row = repo.record_outcome(session, record.id, state="not_found", now=NOW, link_reason="no_detail_link")
    from app.core.config import settings

    assert row.next_attempt_at == NOW + timedelta(minutes=settings.confirm_backoff_base_minutes)


def test_a_retry_time_from_the_gate_is_used_as_is_and_does_not_raise_the_back_off_level(session):
    record = _record(session)
    retry = NOW + timedelta(hours=3, minutes=7)
    row = _outcome(session, record, state="deferred", last_reason="gate_deferred", retry_at=retry)
    assert row.next_attempt_at == retry and row.backoff_level == 0 and row.attempts == 0
    assert row.state == "deferred" and row.last_reason == "gate_deferred"


def test_a_quota_failure_with_a_provider_time_waits_for_that_time(session):
    record = _record(session)
    retry = NOW + timedelta(hours=9)
    row = _outcome(session, record, state="deferred", last_reason="provider_quota", attempted=True, retry_at=retry)
    assert row.next_attempt_at == retry and row.attempts == 1 and row.backoff_level == 0
    # an unparseable reply carries no provider time: it waits by the back-off instead
    again = _outcome(session, record, state="deferred", last_reason="provider_parse", attempted=True)
    assert again.attempts == 2 and again.backoff_level == 1 and again.next_attempt_at == NOW + timedelta(minutes=60)


def test_promotion_clears_the_retry_and_resets_the_back_off(session):
    record = _record(session)
    _outcome(session, record, state="fetch_failed", last_reason="fetch_error")
    row = _outcome(session, record, state="promoted", confirmed=True, attempted=True)
    assert row.state == "promoted" and row.next_attempt_at is None and row.backoff_level == 0
    assert row.confirmed_at == NOW and row.last_reason is None


def test_page_facts_are_stored_and_not_erased_by_a_later_outcome_that_does_not_carry_them(session):
    record = _record(session)
    row = _outcome(
        session, record, state="not_qualified", last_reason="no_deadline", attempted=True,
        official_page_url="https://www.example.org/p/alpha", page_fingerprint="a" * 64, truncated=False,
        deadline_kind=None, eligibility_grounded_count=2,
    )
    assert (row.official_page_url, row.page_fingerprint, row.eligibility_grounded_count) == ("https://www.example.org/p/alpha", "a" * 64, 2)
    later = _outcome(session, record, state="fetch_failed", last_reason="fetch_error")
    assert later.official_page_url == "https://www.example.org/p/alpha" and later.eligibility_grounded_count == 2
    kinds = _outcome(session, record, state="extracted", deadline_kind="rolling", truncated=True)
    assert kinds.deadline_kind == "rolling" and kinds.truncated is True


# -- reason classes only ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("reason", ["page_truncated", "no_deadline", "no_eligibility", "provider_quota", "provider_error",
                                    "provider_parse", "fetch_error", "gate_deferred", "source_not_approved"])
def test_every_documented_reason_class_is_accepted(session, reason):
    record = _record(session)
    assert _outcome(session, record, state="not_qualified", last_reason=reason).last_reason == reason


@pytest.mark.parametrize("link_reason", ["no_detail_link", "ambiguous_link", "off_domain_link", "outside_prefix"])
def test_every_link_reason_class_is_accepted(session, link_reason):
    record = _record(session)
    assert _outcome(session, record, state="not_found", link_reason=link_reason).link_reason == link_reason


@pytest.mark.parametrize(
    "kwargs",
    [
        {"last_reason": "the provider said: quota exceeded for project 123"},  # free text
        {"last_reason": "Page text: The application closes on 15 January"},
        {"link_reason": "https://www.example.org/p/alpha"},
        {"state": "exploded"},
    ],
)
def test_free_text_and_unknown_states_are_refused(session, kwargs):
    record = _record(session)
    kwargs = {"state": "not_found", **kwargs}
    with pytest.raises(ValueError):
        repo.record_outcome(session, record.id, now=NOW, **kwargs)


# -- the counts the operator reads -----------------------------------------------------------------------------------------


def test_the_counts_are_per_state_and_per_reason_class_only(session):
    a, b, c = _record(session), _record(session), _record(session)
    before_state = repo.count_by_state(session)
    before_reason = repo.count_by_reason(session)
    _outcome(session, a, state="not_found", link_reason="no_detail_link")
    _outcome(session, b, state="not_found", link_reason="off_domain_link")
    _outcome(session, c, state="not_qualified", last_reason="no_deadline", attempted=True)
    state, reason = repo.count_by_state(session), repo.count_by_reason(session)
    assert state.get("not_found", 0) - before_state.get("not_found", 0) == 2
    assert state.get("not_qualified", 0) - before_state.get("not_qualified", 0) == 1
    assert reason.get("no_detail_link", 0) - before_reason.get("no_detail_link", 0) == 1
    assert reason.get("off_domain_link", 0) - before_reason.get("off_domain_link", 0) == 1
    assert reason.get("no_deadline", 0) - before_reason.get("no_deadline", 0) == 1
    assert all(isinstance(k, str) and isinstance(v, int) for k, v in {**state, **reason}.items())
