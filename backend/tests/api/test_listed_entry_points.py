"""004 T501 (FR-VERIFY-2, FR-VERIFY-7, FR-PROC-1): `listed` is assigned on re-sighting, from the entry points.

The spec's entry-point map names the scheduler tick and `POST /monitoring/runs` (as operator) for "`listed` assigned on
re-sighting, never `verified`" and "lifecycle and status agree". A fixture record is created by the first check and
re-sighted by the second; `GET /scholarships/{id}` then shows status `listed` with lifecycle `unverified`, never
`verified`, through both entry points. Only the network and the extractor are faked (the run's own seams)."""

import pytest
from sqlalchemy import select

from app.models.scholarship import Scholarship
from app.scheduling import scheduler as sched_mod

# One controllable source, fake fetch and extractor, and the operator/route fixtures of the monitoring entry-point tests.
from tests.api.test_monitoring_entry_points import (  # noqa: F401  (fixtures are used by name)
    World,
    _post,
    operator,
    shared,
    world,
)

NAME = "Alpha Scholarship 2027"


def _page(n: int) -> str:
    # a changed visible text each time: an identical page is skipped as unchanged (003) and never re-sighted
    return f"<html><body><ul><li>{NAME}</li></ul><p>Edition {n}</p></body></html>"


def _record(db_session_factory) -> Scholarship:
    with db_session_factory() as session:
        return session.execute(select(Scholarship).where(Scholarship.name == NAME)).scalar_one()


def _view(user, scholarship_id) -> dict:
    response = user["client"].get(f"/scholarships/{scholarship_id}", headers=user["headers"])
    assert response.status_code == 200, response.text
    return response.json()


def test_tick_a_second_check_makes_the_record_listed_with_lifecycle_unverified(world, authed_user, db_session_factory):
    world.page = _page(1)
    sched_mod._run_scheduled_monitor()  # check 1: the record is created
    created = _view(authed_user, _record(db_session_factory).id)
    assert created["verification_status"] == "unverified"  # a first sighting is not a re-sighting

    world.make_due()
    world.page = _page(2)
    sched_mod._run_scheduled_monitor()  # check 2: the same record is re-sighted on an approved listing

    body = _view(authed_user, _record(db_session_factory).id)
    assert body["verification_status"] == "listed"
    assert body["lifecycle_status"] == "unverified"
    assert body["verification_status"] != "verified" and body["lifecycle_status"] != "verified"


def test_route_a_second_run_makes_the_record_listed_with_lifecycle_unverified(
    operator, world, shared, db_session_factory, monkeypatch
):
    import app.api.monitoring as api_mod

    monkeypatch.setattr(api_mod, "SessionLocal", lambda: shared)
    world.page = _page(1)
    _post(operator)
    world.make_due()
    world.page = _page(2)
    _post(operator)

    body = _view(operator, _record(db_session_factory).id)
    assert body["verification_status"] == "listed"
    assert body["lifecycle_status"] == "unverified"


def test_a_third_check_changes_nothing_further(world, authed_user, db_session_factory):
    for n in (1, 2, 3):
        world.page = _page(n)
        sched_mod._run_scheduled_monitor()
        world.make_due()
    body = _view(authed_user, _record(db_session_factory).id)
    assert (body["verification_status"], body["lifecycle_status"]) == ("listed", "unverified")
