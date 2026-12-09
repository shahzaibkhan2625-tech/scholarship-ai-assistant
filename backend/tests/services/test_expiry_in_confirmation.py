"""006 T663 (FR-FACT-2, FR-FACT-3, SC-003): a grounded deadline that is already past expires the record in the same step.

Nothing else does: not an unknown date, not a failure. Real (rolled-back) database; only the network, the provider
client, the gate and Qdrant are fake."""

import json
from datetime import date

import pytest

from app.core.llm_gate import LlmBudgetDeferred, LlmQuotaExhausted, RequestType
from app.models.scholarship import LifecycleStatus, VerificationStatus
from app.services import record_confirmation as rc
from tests.services.confirmation_world import NOW, World, close_world

PAST = "The application closes on 20 March 2026."
FUTURE = "The application closes on 15 January 2027."
CLOSED = "Applications for this call are now closed."


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()
    close_world()


def _world(session, monkeypatch, sentence=PAST, extra="", **reply_changes):
    world = World(session, monkeypatch, page_extra=f"<p>{sentence}</p>{extra}")
    world.rebuild_pages()
    [record] = world.records
    reply = world.standard_reply(record)
    reply.update(deadline="2026-03-20", deadline_evidence=PAST)
    reply.update(reply_changes)
    world.reply_overrides[record.name] = json.dumps(reply)
    return world, record


def _drain(world):
    return rc.drain_record_confirmation(world.session, now=NOW, fetch=world.fetch, sleep=world.sleep)


def test_a_past_deadline_expires_a_record_that_is_promoted_in_the_same_step(session, monkeypatch):
    world, record = _world(session, monkeypatch)
    _drain(world)
    r = world.refresh(record)
    assert r.deadline == date(2026, 3, 20)
    assert r.verification_status == VerificationStatus.VERIFIED and r.lifecycle_status == LifecycleStatus.EXPIRED


def test_a_past_deadline_expires_a_record_that_does_not_qualify(session, monkeypatch):
    world, record = _world(session, monkeypatch, requirements=[])
    _drain(world)
    r = world.refresh(record)
    assert r.verification_status == VerificationStatus.LISTED and r.lifecycle_status == LifecycleStatus.EXPIRED


def test_a_future_deadline_expires_nothing(session, monkeypatch):
    world, record = _world(session, monkeypatch, FUTURE, deadline="2027-01-15", deadline_evidence=FUTURE)
    _drain(world)
    assert world.refresh(record).lifecycle_status == LifecycleStatus.VERIFIED


@pytest.mark.parametrize("sentence", ["The application closes on 03/04/2026.", "The application closes in spring."])
def test_an_ambiguous_or_unreadable_date_stores_and_expires_nothing(session, monkeypatch, sentence):
    world, record = _world(session, monkeypatch, sentence, deadline="2026-03-04", deadline_evidence=sentence)
    _drain(world)
    r = world.refresh(record)
    assert r.deadline is None and r.lifecycle_status == LifecycleStatus.UNVERIFIED


def test_a_page_that_says_closed_leaves_the_record_closed(session, monkeypatch):
    world, record = _world(session, monkeypatch, extra=f"<p>{CLOSED}</p>", closing_evidence=CLOSED)
    _drain(world)
    r = world.refresh(record)
    assert r.closing_status == "closed" and r.lifecycle_status == LifecycleStatus.CLOSED


@pytest.mark.parametrize("state", [LifecycleStatus.CLOSED, LifecycleStatus.EXPIRED])
def test_closed_and_expired_are_terminal(session, monkeypatch, state):
    world, record = _world(session, monkeypatch)
    row = world.refresh(record)
    row.lifecycle_status = state
    session.commit()
    _drain(world)
    assert world.refresh(record).lifecycle_status == state


@pytest.mark.parametrize(
    "failure",
    ["fetch", "gate", "quota", "unparseable"],
)
def test_a_failure_never_expires_anything(session, monkeypatch, failure):
    world, record = _world(session, monkeypatch)
    row = world.refresh(record)
    row.deadline = date(2026, 3, 20)  # a stored past date: only the sweep may act on it, never a failed step
    session.commit()
    if failure == "fetch":
        world.fetch_failures.add(world.page_url(record))
    elif failure == "gate":
        world.gate.raise_on[RequestType.GENERATE] = LlmBudgetDeferred(world.later(hours=2))
    elif failure == "quota":
        world.gate.raise_on[RequestType.GENERATE] = LlmQuotaExhausted(world.later(hours=2))
    else:
        world.reply_overrides[record.name] = "not json"
    _drain(world)
    assert world.refresh(record).lifecycle_status == LifecycleStatus.UNVERIFIED
