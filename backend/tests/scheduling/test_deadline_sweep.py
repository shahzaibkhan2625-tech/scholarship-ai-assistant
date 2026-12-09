"""006 T664 (FR-FACT-2, FR-PROC-1, SC-003): the daily `deadline_sweep`, from the scheduler function that runs it.

It expires every non-terminal record whose stored deadline is past, whatever its source, with no fetch and no model.
Real (rolled-back) database; a fake clock."""

import inspect
import logging
import uuid
from datetime import date, datetime, timezone

import pytest
from pydantic import ValidationError

from app.core import llm, llm_gate
from app.core.config import Settings, settings
from app.data.repositories import scholarship_repo
from app.models.scholarship import LifecycleStatus, Scholarship, VerificationStatus
from app.scheduling import scheduler as sched_mod
from app.workflows.source_monitor import graph

NOW = datetime(2026, 12, 10, 2, 0, tzinfo=timezone.utc)
PAST, TODAY, FUTURE = date(2026, 3, 20), date(2026, 12, 10), date(2027, 1, 15)


@pytest.fixture
def session(db_session_factory, monkeypatch):
    import app.data.repositories.db as db_mod

    monkeypatch.setattr(db_mod, "SessionLocal", db_session_factory)
    monkeypatch.setattr(sched_mod, "_utcnow", lambda: NOW)
    s = db_session_factory()
    yield s
    s.close()


@pytest.fixture
def no_outside_world(monkeypatch):
    """Any fetch or provider request fails the test."""
    calls = []

    def refuse(*args, **kwargs):
        calls.append("called")
        raise AssertionError("the sweep must not fetch or call a model")

    monkeypatch.setattr("app.tools.web_fetch.safe_get", refuse)
    monkeypatch.setattr(llm, "get_gemini_client", refuse)
    llm_gate.install_gate(None)
    return calls


def _record(session, deadline, lifecycle=LifecycleStatus.UNVERIFIED, status=VerificationStatus.LISTED):
    return scholarship_repo.create(
        session,
        Scholarship(
            name=f"Sweep {uuid.uuid4().hex[:8]}", official_scholarship_url="https://sweep.example.test",
            deadline=deadline, lifecycle_status=lifecycle, verification_status=status,
        ),
    )


def _state(session, record):
    session.expire_all()
    return session.get(Scholarship, record.id).lifecycle_status


def test_every_non_terminal_record_with_a_past_deadline_expires(session, no_outside_world):
    states = [LifecycleStatus.UNVERIFIED, LifecycleStatus.VERIFIED, LifecycleStatus.NEWLY_DISCOVERED,
              LifecycleStatus.UPDATED, LifecycleStatus.STALE, LifecycleStatus.REOPENED]
    records = [_record(session, PAST, state) for state in states]
    verified = _record(session, PAST, LifecycleStatus.VERIFIED, VerificationStatus.VERIFIED)
    sched_mod._run_deadline_sweep()
    assert {_state(session, r) for r in records + [verified]} == {LifecycleStatus.EXPIRED}
    assert session.get(Scholarship, verified.id).verification_status == VerificationStatus.VERIFIED  # both agree
    assert no_outside_world == []


def test_other_records_are_left_alone(session, no_outside_world):
    kept = [
        (_record(session, TODAY), LifecycleStatus.UNVERIFIED),  # the deadline day itself is not past
        (_record(session, FUTURE), LifecycleStatus.UNVERIFIED),
        (_record(session, None), LifecycleStatus.UNVERIFIED),
        (_record(session, PAST, LifecycleStatus.CLOSED), LifecycleStatus.CLOSED),
        (_record(session, PAST, LifecycleStatus.SOURCE_UNAVAILABLE), LifecycleStatus.SOURCE_UNAVAILABLE),
    ]
    sched_mod._run_deadline_sweep()
    for record, state in kept:
        assert _state(session, record) == state


def test_it_is_idempotent_and_logs_the_count_only(session, no_outside_world, caplog):
    record = _record(session, PAST)
    with caplog.at_level(logging.INFO, logger=sched_mod.__name__):
        sched_mod._run_deadline_sweep()
        sched_mod._run_deadline_sweep()
    lines = [r for r in caplog.records if r.getMessage() == "deadline sweep"]
    assert len(lines) == 2 and lines[0].expired >= 1 and lines[1].expired == 0
    assert record.name not in caplog.text and "sweep.example.test" not in caplog.text
    assert _state(session, record) == LifecycleStatus.EXPIRED


def test_a_failing_sweep_never_raises(session, monkeypatch):
    def boom(db, now):
        raise RuntimeError("database unreachable")

    monkeypatch.setattr(scholarship_repo, "expire_past_deadlines", boom)
    sched_mod._run_deadline_sweep()


def test_it_is_not_part_of_a_monitoring_check_or_its_failure_path():
    assert "expire_past_deadlines" not in inspect.getsource(graph)
    assert "_run_deadline_sweep" not in inspect.getsource(sched_mod._run_scheduled_monitor)


def test_the_scheduler_runs_it_once_a_day_at_the_configured_hour(monkeypatch):
    monkeypatch.setattr(settings, "deadline_sweep_hour_utc", 5)
    job = {j.id: j for j in sched_mod.build_scheduler(360).get_jobs()}[sched_mod.DEADLINE_SWEEP_JOB_ID]
    assert job.func is sched_mod._run_deadline_sweep and job.max_instances == 1 and job.coalesce is True
    fields = {f.name: str(f) for f in job.trigger.fields}
    assert fields["hour"] == "5" and fields["minute"] == "0" and str(job.trigger.timezone) == "UTC"


def test_the_hour_setting_defaults_to_two_and_is_bounded(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://app:pw@localhost/db")  # allow-secret
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-0123456789abcdef-0123456789")  # allow-secret
    monkeypatch.delenv("DEADLINE_SWEEP_HOUR_UTC", raising=False)
    assert Settings(_env_file=None).deadline_sweep_hour_utc == 2
    for bad in ("-1", "24"):
        monkeypatch.setenv("DEADLINE_SWEEP_HOUR_UTC", bad)
        with pytest.raises(ValidationError):
            Settings(_env_file=None)


def test_the_start_up_configuration_line_names_the_hour(monkeypatch, caplog):
    monkeypatch.setattr(sched_mod, "_source_overrides", lambda: [])
    with caplog.at_level(logging.INFO):
        sched_mod._log_configuration(360)
    [record] = [r for r in caplog.records if r.getMessage() == "scheduler configuration"]
    assert record.deadline_sweep_hour_utc == settings.deadline_sweep_hour_utc
