"""004 T563 (FR-DATA-6, audit AL-06, AL-07, AL-11, AL-13, OQ-3, OQ-4): the four alert gaps, from the events that trigger them.

AL-06 a profile edit between two matches is a new baseline and sends no `eligibility_changed` alert (a NULL fingerprint on a
pre-004 prior counts as different once). AL-07 a new record whose only unknown hard criterion is the deadline alerts, with its
verification status and `deadline_unknown`. AL-11 an owner x event pair that sends no alert writes no `matches` row and makes no
soft-preference provider call unless a hard result is favourable. AL-13 when the cap is hit the run records `alerts_dropped` and
logs once with the count. Started at the monitoring run and read back at `GET /alerts` and `GET /monitoring/runs/{id}`. Only the
network, the extractor and the soft-preference provider are fake."""

import logging
from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app.models.alert import Alert
from app.models.match import EligibilityVerdict, Match, MatchStrength
from app.models.monitoring import MonitoringRun
from app.models.scholarship import Scholarship
from app.services.alerts import RematchBudget
from tests.alert_helpers import FUTURE, PAST, FakeChannel, build_monitor_env, cand


@pytest.fixture
def env(db_session_factory, monkeypatch):
    e = build_monitor_env(db_session_factory, monkeypatch)
    calls = {"soft": 0}

    def counting_soft(*a, **k):
        calls["soft"] += 1
        return [], []

    monkeypatch.setattr("app.services.matching.produce_soft_preference_outcomes", counting_soft)
    e.soft_calls = calls
    try:
        yield e
    finally:
        e.session.close()


def _run(env, **kwargs):
    """One monitoring run. The test connection keeps everything in one transaction, so `created_at` ties between matches; age the
    existing ones first so the latest match of each run is unambiguous (the same device as the alert-flow integration test)."""
    env.session.execute(update(Match).values(created_at=Match.created_at - timedelta(minutes=1)))
    env.session.commit()
    return env.run(**kwargs)


def _record(env, name):
    env.session.expire_all()
    return env.session.execute(select(Scholarship).where(Scholarship.name == name)).scalar_one()


def _matches(env, user_id):
    env.session.expire_all()
    return env.session.execute(select(func.count()).select_from(Match).where(Match.user_id == user_id)).scalar_one()


def _alerts(client, headers):
    return client.get("/alerts", headers=headers).json()


# -- AL-06 -----------------------------------------------------------------------------------------------------------------


def _as_owner(env, authed_user):
    """The authenticated user is the alert owner (the monitor's owner selection is scoped to the users a test lists)."""
    client, headers = authed_user["client"], authed_user["headers"]
    client.put("/profile", headers=headers, json={"nationality": "Pakistani"})
    env.users.append(authed_user["user_id"])
    return client, headers


def _match_on_demand(client, headers, record):
    response = client.post(f"/scholarships/{record.id}/match", headers=headers)
    assert response.status_code == 200, response.text


def test_a_profile_edit_between_two_matches_is_a_new_baseline_and_sends_no_eligibility_alert(env, authed_user):
    client, headers = _as_owner(env, authed_user)
    source = env.make_source()
    name = env.name("Baseline")
    env.listing.by_host[source.domain] = [cand(name, deadline=PAST)]
    _run(env, alert_channels={"in_app": FakeChannel("in_app")})
    record = _record(env, name)
    _match_on_demand(client, headers, record)  # the prior match (deadline passed: a hard fail)

    client.put("/profile", headers=headers, json={"nationality": "Bangladeshi"})  # a matching-relevant edit
    env.listing.by_host[source.domain] = [cand(name, deadline=FUTURE)]  # the deadline check now passes
    channels = {"in_app": FakeChannel("in_app")}
    _run(env, alert_channels=channels)
    assert [a for a in _alerts(client, headers) if a["change_summary"]["kind"] == "eligibility_changed"] == []
    assert _matches(env, authed_user["user_id"]) == 2  # the new baseline was written, even though nothing was sent

    env.listing.by_host[source.domain] = [cand(name, deadline=PAST)]  # unchanged profile: the next change compares to the baseline
    _run(env, alert_channels=channels)
    changed = [a for a in _alerts(client, headers) if a["change_summary"]["kind"] == "eligibility_changed"]
    assert len(changed) == 1


def test_a_prior_match_without_a_fingerprint_counts_as_different_once(env, authed_user, db_session_factory):
    client, headers = _as_owner(env, authed_user)
    source = env.make_source()
    name = env.name("Legacy")
    env.listing.by_host[source.domain] = [cand(name, deadline=PAST)]
    _run(env, alert_channels={"in_app": FakeChannel("in_app")})
    record = _record(env, name)
    env.session.add(  # a pre-004 prior: no fingerprint
        Match(user_id=authed_user["user_id"], scholarship_id=record.id, eligibility_verdict=EligibilityVerdict.NOT,
              match_strength=MatchStrength.NOT, hard_constraints=[{"criterion": "deadline", "result": "fail", "evidence": "x"}],
              profile_fingerprint=None)
    )
    env.session.commit()
    channels = {"in_app": FakeChannel("in_app")}
    env.listing.by_host[source.domain] = [cand(name, deadline=FUTURE)]
    _run(env, alert_channels=channels)
    assert [a for a in _alerts(client, headers) if a["change_summary"]["kind"] == "eligibility_changed"] == []  # different once
    env.listing.by_host[source.domain] = [cand(name, deadline=PAST)]
    _run(env, alert_channels=channels)
    assert len([a for a in _alerts(client, headers) if a["change_summary"]["kind"] == "eligibility_changed"]) == 1


# -- AL-07 -----------------------------------------------------------------------------------------------------------------


def test_a_new_record_whose_only_unknown_criterion_is_the_deadline_alerts_with_its_status(env, authed_user):
    client, headers = _as_owner(env, authed_user)
    source = env.make_source()
    name = env.name("Undated")
    env.listing.by_host[source.domain] = [cand(name, deadline=None)]
    _run(env, alert_channels={"in_app": FakeChannel("in_app")})
    record = _record(env, name)
    [alert] = _alerts(client, headers)
    summary = alert["change_summary"]
    assert summary["kind"] == "new_match" and summary["deadline_unknown"] is True
    assert summary["verification_status"] == record.verification_status.value
    assert summary["verdict"] == "unknown_requires_verification"


def test_another_unknown_hard_criterion_keeps_the_new_record_quiet(env, authed_user):
    client, headers = _as_owner(env, authed_user)
    client.post("/profile/criteria", headers=headers, json={"dimension": "test", "operator": "=", "value": None, "kind": "hard_constraint"})
    source = env.make_source()
    env.listing.by_host[source.domain] = [cand(env.name("Undated2"), deadline=None)]
    _run(env, alert_channels={"in_app": FakeChannel("in_app")})
    assert _alerts(client, headers) == []  # the deadline AND a test requirement are unknown: not the BR-06 case


def test_a_new_record_with_a_passed_deadline_stays_quiet(env, authed_user):
    client, headers = _as_owner(env, authed_user)
    source = env.make_source()
    env.listing.by_host[source.domain] = [cand(env.name("Gone"), deadline=PAST)]
    _run(env, alert_channels={"in_app": FakeChannel("in_app")})
    assert _alerts(client, headers) == []


# -- AL-11 -----------------------------------------------------------------------------------------------------------------


def test_a_pair_that_sends_no_alert_writes_no_match_row_and_makes_no_soft_call(env, authed_user):
    _as_owner(env, authed_user)
    source = env.make_source()
    env.listing.by_host[source.domain] = [cand(env.name("Past"), deadline=PAST)]  # a hard fail and nothing favourable
    _run(env, alert_channels={"in_app": FakeChannel("in_app")})
    assert _matches(env, authed_user["user_id"]) == 0
    assert env.soft_calls["soft"] == 0


def test_a_pair_with_a_favourable_hard_result_asks_for_the_soft_preferences_and_writes_the_row_with_its_alert(env, authed_user):
    client, headers = _as_owner(env, authed_user)
    source = env.make_source()
    env.listing.by_host[source.domain] = [cand(env.name("Open"), deadline=FUTURE)]
    _run(env, alert_channels={"in_app": FakeChannel("in_app")})
    assert env.soft_calls["soft"] == 1
    assert _matches(env, authed_user["user_id"]) == 1
    [alert] = _alerts(client, headers)
    assert alert["change_summary"]["kind"] == "new_match"


def test_the_alert_decision_does_not_depend_on_the_soft_preference_call():
    """With no PASS among the hard results, soft outcomes cannot change the eligibility verdict, so skipping the soft call
    cannot change what the alert rule sees."""
    import uuid

    from app.agents.matching.agent import build_verdict
    from app.schemas.match import CriterionOutcome, CriterionResult

    def hard(*pairs):
        return [CriterionOutcome(criterion=c, result=CriterionResult(r), evidence="e") for c, r in pairs]

    met = [CriterionOutcome(criterion="soft", result=CriterionResult.MET, evidence="e")]
    for pairs in ([("deadline", "fail")], [("deadline", "unknown")], [("deadline", "unknown"), ("gpa", "fail")]):
        with_soft = build_verdict(uuid.uuid4(), hard(*pairs), met, [], [])
        without = build_verdict(uuid.uuid4(), hard(*pairs), [], [], [])
        assert with_soft.eligibility_verdict == without.eligibility_verdict


# -- AL-13 -----------------------------------------------------------------------------------------------------------------


def test_when_the_cap_is_hit_the_run_records_the_dropped_pairs_and_logs_once(env, caplog, make_user, client):
    env.add_owner()
    env.add_owner()
    env.add_owner()
    source = env.make_source()
    env.listing.by_host[source.domain] = [cand(env.name("Capped"), deadline=FUTURE)]
    with caplog.at_level(logging.WARNING):
        run = _run(env, alert_channels={"in_app": FakeChannel("in_app")}, rematch_budget=RematchBudget(1))
    assert run.alerts_dropped == 2  # three owners x one event, one processed
    cap_logs = [r for r in caplog.records if "cap" in r.message.lower() and "dropped" in r.message.lower()]
    assert len(cap_logs) == 1 and "2" in cap_logs[0].getMessage()
    row = env.session.get(MonitoringRun, run.id)
    assert row.alerts_dropped == 2
    operator = make_user(is_operator=True)
    detail = client.get(f"/monitoring/runs/{run.id}", headers=operator["headers"])
    assert detail.status_code == 200 and detail.json()["alerts_dropped"] == 2


def test_a_run_that_stays_under_the_cap_drops_nothing(env):
    env.add_owner()
    source = env.make_source()
    env.listing.by_host[source.domain] = [cand(env.name("Roomy"), deadline=FUTURE)]
    run = _run(env, alert_channels={"in_app": FakeChannel("in_app")}, rematch_budget=RematchBudget(10))
    assert run.alerts_dropped == 0
