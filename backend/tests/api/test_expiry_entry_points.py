"""004 T551 (FR-DATA-3, audit SM-02, LF-02, V-10, SC-011): the deterministic deadline sweep, from its entry points.

Started at `POST /monitoring/runs` (as operator) and at the scheduler tick `_run_scheduled_monitor`, with the monitoring
tests' own world (a registered source, a controllable page, an injected clock). A record with a past deadline becomes
`expired` through `_write_lifecycle`; a record without a deadline is untouched (a no-op on today's data); a failed fetch or
a provider failure never expires or closes; a terminal state is not overwritten; a deadline moved into the future lifts
`expired` as it does today."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.llm_gate import LlmQuotaExhausted
from app.models.scholarship import LifecycleStatus, Scholarship
from app.scheduling import scheduler as sched_mod
from app.tools.extract_listing import ExtractedListingCandidate, ExtractListingOutput
from app.tools.web_fetch import FetchResult
from tests.api.test_monitoring_entry_points import _post, operator, shared, world  # noqa: F401  (fixtures)

PAST_CLOCK = datetime(2027, 6, 1, 12, 0, tzinfo=timezone.utc)  # after the world's candidate deadline (2027-03-01)


def _record(factory, source_id):
    from app.data.repositories import scholarship_repo

    with factory() as session:
        [record] = scholarship_repo.list_for_source(session, source_id)
        return record.lifecycle_status, record.deadline, record.id


def _candidate_named(name, deadline):
    def extract(html, *, source_url):
        candidate = ExtractedListingCandidate(name=name, degree_level="PhD", deadline=deadline)
        return ExtractListingOutput(candidates=[candidate], accepted_count=1, rejected_count=0)

    return extract


def _candidate(deadline):
    return _candidate_named("Alpha Scholarship 2027", deadline)


def test_route_a_record_with_a_past_deadline_becomes_expired(operator, world, shared, db_session_factory, monkeypatch):  # noqa: F811
    import app.api.monitoring as api_mod

    monkeypatch.setattr(api_mod, "SessionLocal", lambda: shared)
    world.t = PAST_CLOCK
    _post(operator)
    status, deadline, _ = _record(db_session_factory, world.source_id)
    assert deadline.isoformat() == "2027-03-01" and status == LifecycleStatus.EXPIRED


def test_route_a_record_without_a_deadline_is_untouched(operator, world, shared, db_session_factory, monkeypatch):  # noqa: F811
    import app.api.monitoring as api_mod

    monkeypatch.setattr(api_mod, "SessionLocal", lambda: shared)
    world.extract = _candidate(None)
    world.t = PAST_CLOCK
    _post(operator)
    status, deadline, _ = _record(db_session_factory, world.source_id)
    assert deadline is None and status != LifecycleStatus.EXPIRED


def test_route_a_failed_fetch_never_expires_a_record(operator, world, shared, db_session_factory, monkeypatch):  # noqa: F811
    import app.api.monitoring as api_mod

    monkeypatch.setattr(api_mod, "SessionLocal", lambda: shared)
    _post(operator)  # the clock is today: the 2027-03-01 deadline is still ahead
    before, _, _ = _record(db_session_factory, world.source_id)
    assert before != LifecycleStatus.EXPIRED
    world.make_due()
    world.t = PAST_CLOCK
    world.fetch = lambda url, headers=None: FetchResult(url=url, success=False, error="Could not reach URL: refused")
    detail = _post(operator)
    assert detail["sources_failed"] == 1
    after, _, _ = _record(db_session_factory, world.source_id)
    assert after not in (LifecycleStatus.EXPIRED, LifecycleStatus.CLOSED)


def test_route_a_provider_failure_never_expires_a_record(operator, world, shared, db_session_factory, monkeypatch):  # noqa: F811
    import app.api.monitoring as api_mod

    monkeypatch.setattr(api_mod, "SessionLocal", lambda: shared)
    _post(operator)
    world.make_due()
    world.t = PAST_CLOCK
    world.page = "<html><body><ul><li>Alpha Scholarship 2027</li><li>Beta Grant</li></ul></body></html>"
    world.error = LlmQuotaExhausted(retry_at=world.t + timedelta(hours=2))
    detail = _post(operator)
    assert detail["sources_deferred"] == 1
    status, _, _ = _record(db_session_factory, world.source_id)
    assert status not in (LifecycleStatus.EXPIRED, LifecycleStatus.CLOSED)


def test_route_a_terminal_state_is_not_overwritten(operator, world, shared, db_session_factory, monkeypatch):  # noqa: F811
    import app.api.monitoring as api_mod

    monkeypatch.setattr(api_mod, "SessionLocal", lambda: shared)
    _post(operator)
    _, _, record_id = _record(db_session_factory, world.source_id)
    with db_session_factory() as session:
        session.get(Scholarship, record_id).lifecycle_status = LifecycleStatus.CLOSED
        session.commit()
    world.make_due()
    world.t = PAST_CLOCK
    world.page = "<html><body><ul><li>Beta Grant</li></ul></body></html>"  # Alpha is no longer listed: no re-opening sighting
    world.extract = _candidate_named("Beta Grant", None)
    _post(operator)
    with db_session_factory() as session:
        alpha = session.execute(select(Scholarship).where(Scholarship.name == "Alpha Scholarship 2027")).scalars().all()
    assert [r.lifecycle_status for r in alpha] == [LifecycleStatus.CLOSED]  # past deadline, but closed is terminal


def test_route_a_deadline_moved_into_the_future_lifts_expired(operator, world, shared, db_session_factory, monkeypatch):  # noqa: F811
    import app.api.monitoring as api_mod

    monkeypatch.setattr(api_mod, "SessionLocal", lambda: shared)
    world.t = PAST_CLOCK
    _post(operator)
    assert _record(db_session_factory, world.source_id)[0] == LifecycleStatus.EXPIRED
    world.make_due()
    # the page states the new date (004 P4-LD-3: a monitored change counts only when the page states it)
    world.page = "<html><body><ul><li>Alpha Scholarship 2027</li><li>changed: closes 1 January 2028</li></ul></body></html>"
    world.extract = _candidate("2028-01-01")
    _post(operator)
    status, deadline, _ = _record(db_session_factory, world.source_id)
    assert deadline.isoformat() == "2028-01-01" and status == LifecycleStatus.UPDATED


def test_tick_expires_a_past_deadline_record_and_a_later_tick_leaves_it_alone(world, db_session_factory):  # noqa: F811
    world.t = PAST_CLOCK
    sched_mod._run_scheduled_monitor()
    assert _record(db_session_factory, world.source_id)[0] == LifecycleStatus.EXPIRED
    world.make_due()  # the page is unchanged: the cheap check still leaves the expired record as it is
    sched_mod._run_scheduled_monitor()
    assert _record(db_session_factory, world.source_id)[0] == LifecycleStatus.EXPIRED


def test_the_sweep_goes_through_write_lifecycle(world, db_session_factory, monkeypatch):  # noqa: F811
    from app.workflows.source_monitor import graph as monitor_graph

    calls = []
    real = monitor_graph._write_lifecycle

    def spy(db, scholarship, target):
        calls.append(target)
        return real(db, scholarship, target)

    monkeypatch.setattr(monitor_graph, "_write_lifecycle", spy)
    world.t = PAST_CLOCK
    sched_mod._run_scheduled_monitor()
    assert LifecycleStatus.EXPIRED in calls
