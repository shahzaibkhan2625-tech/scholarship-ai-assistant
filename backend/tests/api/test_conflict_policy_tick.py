"""004 T589 (FR-VERIFY-10; added by the T586 audit): the monitoring-path rule of the conflict policy, started at the scheduler tick.

`tests/api/test_conflict_policy_live.py` proves the rule at the monitoring run; the spec's entry-point map names the tick and
`POST /monitoring/runs` for it, so this starts at `_run_scheduled_monitor()` and at the route. A field whose stored value came
from an official-page confirmation is not overwritten by a listing value, and no `updated` event arises."""

from datetime import date, datetime, timezone

from sqlalchemy import select

from app.models.scholarship import ScholarshipField
from app.scheduling import scheduler as sched_mod
from app.tools.extract_listing import ExtractedListingCandidate, ExtractListingOutput
from tests.api.test_monitoring_entry_points import _post, operator, shared, world  # noqa: F401  (fixtures)


def _candidate(deadline):
    def extract(html, *, source_url):
        candidate = ExtractedListingCandidate(name="Alpha Scholarship 2027", degree_level="PhD", deadline=deadline)
        return ExtractListingOutput(candidates=[candidate], accepted_count=1, rejected_count=0)

    return extract


def _confirm(factory, source_id, deadline):
    from app.data.repositories import scholarship_repo

    with factory() as session:
        [record] = scholarship_repo.list_for_source(session, source_id)
        record.deadline = date.fromisoformat(deadline)
        session.add(
            ScholarshipField(
                scholarship_id=record.id, key="deadline", value=deadline, value_status="known", confidence="verified",
                evidence_snippet="The application closes.", last_verified_at=datetime.now(timezone.utc),
            )
        )
        session.commit()


def _deadline(factory, source_id):
    from app.data.repositories import scholarship_repo

    with factory() as session:
        [record] = scholarship_repo.list_for_source(session, source_id)
        priors = [f for f in session.execute(select(ScholarshipField).where(ScholarshipField.scholarship_id == record.id)).scalars() if f.key == "_prior:deadline"]
        return record.deadline, priors


def test_tick_a_confirmed_deadline_is_not_overwritten_by_a_listing_value(world, db_session_factory):  # noqa: F811
    sched_mod._run_scheduled_monitor()  # the record is created from the listing (2027-03-01)
    _confirm(db_session_factory, world.source_id, "2027-05-05")  # an official page said 5 May
    world.make_due()
    world.page = "<html><body><ul><li>Alpha Scholarship 2027 closes on 9 September 2027</li></ul></body></html>"  # the page states the new date
    world.extract = _candidate("2027-09-09")
    sched_mod._run_scheduled_monitor()
    deadline, priors = _deadline(db_session_factory, world.source_id)
    assert deadline == date(2027, 5, 5) and priors == []


def test_route_a_confirmed_deadline_is_not_overwritten_by_a_listing_value(operator, world, shared, db_session_factory, monkeypatch):  # noqa: F811
    import app.api.monitoring as api_mod

    monkeypatch.setattr(api_mod, "SessionLocal", lambda: shared)
    _post(operator)
    _confirm(db_session_factory, world.source_id, "2027-05-05")
    world.make_due()
    world.page = "<html><body><ul><li>Alpha Scholarship 2027 closes on 9 September 2027</li></ul></body></html>"
    world.extract = _candidate("2027-09-09")
    detail = _post(operator)
    deadline, priors = _deadline(db_session_factory, world.source_id)
    assert deadline == date(2027, 5, 5) and priors == [] and detail["changes_detected"] == 0


def test_tick_an_unconfirmed_deadline_is_still_updated_from_the_listing(world, db_session_factory):  # noqa: F811
    sched_mod._run_scheduled_monitor()
    world.make_due()
    world.page = "<html><body><ul><li>Alpha Scholarship 2027 closes on 9 September 2027</li></ul></body></html>"
    world.extract = _candidate("2027-09-09")
    sched_mod._run_scheduled_monitor()
    deadline, priors = _deadline(db_session_factory, world.source_id)
    assert deadline == date(2027, 9, 9) and len(priors) == 1  # ADR-0006: a listing may update a value that came from a listing
