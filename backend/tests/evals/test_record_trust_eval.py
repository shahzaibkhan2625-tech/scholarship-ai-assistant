"""004 T580 (FR-VERIFY-1, SC-002, constitution Principle V): the scored `record_trust` eval case.

The case is a zero-tolerance gate (threshold 1.0): `verified` only for the qualifying record and the record with a grounded
non-date deadline state. A rule that is made too lenient must score below the threshold. A second test drives the same fixtures
through the REAL confirmation step and the database (fake network, provider, gate and Qdrant) so the eval cannot drift from
production."""

import json

import pytest

from evals import runner
from evals.cases import record_trust
from evals.cases.record_trust import fixtures, status_of
from app.models.scholarship import VerificationStatus
from app.services import fact_grounding
from app.services import record_confirmation as rc
from tests.services.confirmation_world import NOW, World, close_world


def test_the_case_scores_one_on_the_real_rule():
    assert record_trust.score() == 1.0


def test_the_runner_registers_the_case_with_threshold_one():
    cases = {c.name: c for c in runner.CASES}
    assert "record_trust" in cases and cases["record_trust"].threshold == 1.0
    assert runner.score_case(cases["record_trust"]) == 1.0


def test_only_the_qualifying_record_and_the_non_date_state_are_verified():
    assert {f.name for f in fixtures() if status_of(f) == "verified"} == {"qualifies", "non-date deadline state"}
    assert len(fixtures()) == 7


def test_a_lenient_rule_scores_below_the_threshold(monkeypatch):
    monkeypatch.setattr(fact_grounding, "qualification", lambda grounded: None)  # everything qualifies
    monkeypatch.setattr(record_trust, "qualification", lambda grounded: None)
    assert record_trust.score() < 1.0


def test_a_rule_that_trusts_the_model_labels_scores_below_the_threshold(monkeypatch):
    # the self-labelling fixture must not pass because its eligibility "looks" known: count it when the model says so
    original = record_trust.ground_facts

    def trusting(page_text, extracted):
        grounded = original(page_text, extracted)
        from dataclasses import replace

        return replace(grounded, eligibility_grounded_count=1, deadline_kind="date", deadline_snippet="x", truncated=False)

    monkeypatch.setattr(record_trust, "ground_facts", trusting)
    assert record_trust.score() < 1.0


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()
    close_world()


def test_the_real_confirmation_step_agrees_with_the_eval_on_every_fixture(session, monkeypatch):
    cases = [f for f in fixtures() if f.page_text is not None]
    world = World(session, monkeypatch, records=len(cases))
    for record, case in zip(world.records, cases):
        world.pages[world.page_url(record)] = f"<html><body><h1>{record.name}</h1><p>{case.page_text}</p></body></html>"
        reply = case.extracted.model_dump(mode="json")
        reply["name"] = record.name
        world.reply_overrides[record.name] = json.dumps(reply)
    rc.drain_record_confirmation(session, now=NOW, fetch=world.fetch, sleep=world.sleep, limit=len(cases))
    for record, case in zip(world.records, cases):
        status = world.refresh(record).verification_status
        assert (status == VerificationStatus.VERIFIED) == (case.expected == "verified"), case.name
        assert (status == VerificationStatus.VERIFIED) == (status_of(case) == "verified"), case.name


# -- 006 T668 (FR-FACT-4, SC-002): three page-set cases ---------------------------------------------------------------------


def test_the_three_page_set_cases_are_scored_with_the_seven():
    cases = record_trust.pageset_fixtures()
    assert [c.name for c in cases] == ["azs short statement", "intro plus siblings", "paraphrased quota"]
    assert {c.name: record_trust.status_of_set(c) for c in cases} == {
        "azs short statement": "verified", "intro plus siblings": "verified", "paraphrased quota": "listed",
    }
    assert record_trust.score() == 1.0


def test_a_lenient_page_set_grounding_makes_the_gate_fail(monkeypatch):
    from dataclasses import replace

    original = record_trust.ground_facts_for_set

    def lenient(pages, extracted):
        return replace(original(pages, extracted), eligibility_grounded_count=1)  # any requirement counts

    monkeypatch.setattr(record_trust, "ground_facts_for_set", lenient)
    assert record_trust.score() < 1.0
    assert runner.score_case({c.name: c for c in runner.CASES}["record_trust"]) < 1.0


def test_the_real_confirmation_step_agrees_with_the_eval_on_the_page_set_cases(session, monkeypatch):
    from tests.services.pageset_world import PageSetWorld

    cases = record_trust.pageset_fixtures()
    world = PageSetWorld(session, monkeypatch, records=len(cases), siblings={})
    for record, case in zip(world.records, cases):
        (_, intro_text), *siblings = case.pages
        links = "".join(f'<a href="{world.directory(record)}{role}.aspx">{role}</a>' for role, _ in siblings)
        world.pages[world.page_url(record)] = f"<html><body><h1>{record.name}</h1>{links}<p>{intro_text}</p></body></html>"
        for role, text in siblings:
            world.pages[world.sibling_url(record, f"{role}.aspx")] = f"<html><body><p>{text}</p></body></html>"
        reply = case.extracted.model_dump(mode="json")
        reply["name"] = record.name
        world.reply_overrides[record.name] = json.dumps(reply)
    rc.drain_record_confirmation(session, now=NOW, fetch=world.fetch, sleep=world.sleep, limit=len(cases))
    for record, case in zip(world.records, cases):
        verified = world.refresh(record).verification_status == VerificationStatus.VERIFIED
        assert verified == (case.expected == "verified"), case.name
        assert verified == (record_trust.status_of_set(case) == "verified"), case.name
