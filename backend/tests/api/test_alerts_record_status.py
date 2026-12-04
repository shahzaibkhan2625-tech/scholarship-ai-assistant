"""004 T507 (FR-VERIFY-6): an alert shows the status of its record.

Starts at `GET /alerts` after a monitoring run (the 002 monitor environment: scoped source, fake fetch, fake extractor,
fake channels). `change_summary` carries `verification_status`: `unverified` for a record the run has just created, and
`listed` once a later run re-sighted it (a re-sighting makes a record `listed`, never `verified`). Real (rolled-back) DB."""

import pytest

from app.models.monitoring import MonitoringStatus
from tests.alert_helpers import FakeChannel, build_monitor_env, cand, make_profile


@pytest.fixture
def env(db_session_factory, monkeypatch):
    e = build_monitor_env(db_session_factory, monkeypatch)
    e.channels = {"in_app": FakeChannel("in_app"), "email": FakeChannel("email")}
    try:
        yield e
    finally:
        e.session.close()


def _alerts(user):
    response = user["client"].get("/alerts", headers=user["headers"])
    assert response.status_code == 200
    return response.json()


def test_a_new_record_alert_shows_the_status_the_record_has_when_it_is_created(env, authed_user):
    make_profile(env.session, authed_user["user_id"])
    env.users.append(authed_user["user_id"])
    source = env.make_source()
    name = env.name("Alpha")
    env.listing.by_host[source.domain] = [cand(name)]

    run = env.run(alert_channels=env.channels)
    assert run.status == MonitoringStatus.COMPLETED

    [alert] = [a for a in _alerts(authed_user) if a["change_summary"]["scholarship_name"] == name]
    assert alert["change_summary"]["kind"] == "new_match"
    assert alert["change_summary"]["verification_status"] == "unverified"


def test_an_alert_for_a_re_sighted_record_shows_listed(env, authed_user):
    make_profile(env.session, authed_user["user_id"])
    env.users.append(authed_user["user_id"])
    source = env.make_source()
    name = env.name("Beta")
    env.listing.by_host[source.domain] = [cand(name)]
    env.run(alert_channels=env.channels)  # run 1: the record is created, the owner gets a match row

    # run 2: the record is re-sighted (so it becomes `listed`) and its deadline moved into the past, which changes the
    # hard-constraint result set and therefore alerts the owner
    env.listing.by_host[source.domain] = [cand(name, deadline="2020-01-01")]
    run = env.run(alert_channels=env.channels)
    assert run.status == MonitoringStatus.COMPLETED

    mine = [a for a in _alerts(authed_user) if a["change_summary"]["scholarship_name"] == name]
    changed = [a for a in mine if a["change_summary"]["kind"] == "eligibility_changed"]
    assert len(changed) == 1
    assert changed[0]["change_summary"]["verification_status"] == "listed"
