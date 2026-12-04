"""004 T531 (FR-VERIFY-3, FR-PROC-1): the scheduler tick runs the confirmation step.

Starts at `_run_scheduled_monitor()`. The step runs AFTER the classify drain, runs even when the monitor run failed,
never raises (a failure is logged and the session rolled back), and does no network or provider work when nothing is
due. The end-to-end test promotes a record from the tick with only the network, the provider client, the gate and Qdrant
faked."""

import logging

import pytest
from sqlalchemy.exc import OperationalError

from app.models.scholarship import VerificationStatus
from app.scheduling import scheduler as sched_mod
from app.services import record_confirmation as rc
from tests.services.confirmation_world import NOW, World, close_world


@pytest.fixture
def calls(monkeypatch):
    order: list[str] = []
    monkeypatch.setattr(sched_mod, "_monitoring_tick", lambda session: order.append("monitor"))
    monkeypatch.setattr(sched_mod, "_drain_classify_queue", lambda session: order.append("classify"))
    return order


@pytest.fixture
def shared_sessions(db_session_factory, monkeypatch):
    import app.data.repositories.db as db_mod

    monkeypatch.setattr(db_mod, "SessionLocal", db_session_factory)


def test_the_confirmation_step_runs_after_the_classify_drain(calls, shared_sessions, monkeypatch):
    monkeypatch.setattr(rc, "drain_record_confirmation", lambda session, **kw: calls.append("confirm") or rc.DrainResult())
    sched_mod._run_scheduled_monitor()
    assert calls == ["monitor", "classify", "confirm"]


def test_it_runs_even_when_the_monitor_run_failed(calls, shared_sessions, monkeypatch):
    def failing(session):
        calls.append("monitor")
        raise RuntimeError("the monitoring run failed")

    monkeypatch.setattr(sched_mod, "_monitoring_tick", failing)
    monkeypatch.setattr(rc, "drain_record_confirmation", lambda session, **kw: calls.append("confirm") or rc.DrainResult())
    sched_mod._run_scheduled_monitor()  # must not raise
    assert calls == ["monitor", "classify", "confirm"]


@pytest.mark.parametrize("error", [RuntimeError("boom"), OperationalError("select 1", {}, Exception("connection lost"))])
def test_it_never_raises_logs_and_rolls_the_session_back(calls, shared_sessions, monkeypatch, caplog, error):
    rolled_back = []
    monkeypatch.setattr(sched_mod, "safe_rollback", lambda session: rolled_back.append(session))

    def failing(session, **kw):
        raise error

    monkeypatch.setattr(rc, "drain_record_confirmation", failing)
    with caplog.at_level(logging.ERROR, logger=sched_mod.logger.name):
        sched_mod._run_scheduled_monitor()  # a failed step retries on the next tick and never kills the scheduler thread
    assert calls == ["monitor", "classify"]
    assert len(rolled_back) == 1
    assert any("record confirmation" in record.getMessage() for record in caplog.records)


def test_a_failing_classify_drain_does_not_stop_the_confirmation_step(shared_sessions, monkeypatch):
    from app.services import classify_backfill

    seen = []
    monkeypatch.setattr(sched_mod, "_monitoring_tick", lambda session: None)

    def failing_classify(session, **kw):
        seen.append("classify")
        raise RuntimeError("classify drain failed")  # the real helper `_drain_classify_queue` swallows it

    monkeypatch.setattr(classify_backfill, "drain_classify_pending", failing_classify)
    monkeypatch.setattr(rc, "drain_record_confirmation", lambda session, **kw: seen.append("confirm") or rc.DrainResult())
    sched_mod._run_scheduled_monitor()
    assert seen == ["classify", "confirm"]


def test_nothing_due_means_no_network_no_provider_and_no_log_line(shared_sessions, monkeypatch, caplog):
    monkeypatch.setattr(sched_mod, "_monitoring_tick", lambda session: None)
    monkeypatch.setattr(sched_mod, "_drain_classify_queue", lambda session: None)
    touched = []
    monkeypatch.setattr(rc, "fetch_url", lambda url, **kw: touched.append(url))
    monkeypatch.setattr(rc, "extract_requirements_from_page", lambda *a, **kw: touched.append("provider"))
    with caplog.at_level(logging.INFO):
        sched_mod._run_scheduled_monitor()
    assert touched == []
    assert not any(r.getMessage() == "record confirmation" for r in caplog.records)  # skipped silently


def test_the_tick_promotes_a_record_end_to_end_and_logs_counts_without_names(db_session_factory, shared_sessions, monkeypatch, caplog):
    session = db_session_factory()
    world = World(session, monkeypatch)
    [record] = world.records
    monkeypatch.setattr(sched_mod, "_monitoring_tick", lambda s: None)
    monkeypatch.setattr(rc, "fetch_url", world.fetch)
    monkeypatch.setattr(rc, "_sleep", world.sleep)
    try:
        with caplog.at_level(logging.INFO):
            sched_mod._run_scheduled_monitor()
        refreshed = world.refresh(record)
        assert refreshed.verification_status == VerificationStatus.VERIFIED
        assert world.gate.classes() == {("generate", "backfill"), ("embed", "backfill")}
        lines = [r for r in caplog.records if r.getMessage() == "record confirmation"]
        assert len(lines) == 1
        assert lines[0].considered == 1 and lines[0].promoted == 1
        text = " ".join(str(v) for v in lines[0].__dict__.values())
        assert record.name not in text and world.host not in text  # counts only: no name, no URL
    finally:
        session.close()
        close_world()
