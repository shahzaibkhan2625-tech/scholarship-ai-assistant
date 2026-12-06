"""004 T559 (FR-VERIFY-10, audit S-09, SC-002): the conflict policy actually runs in the live paths.

The policy function is unchanged (official, then recent, then reliable, else `conflicting`) and no model decides anything.
Ingestion: two disagreeing sources through `POST /discovery` go through the policy; a tie is `conflicting` with both values
kept. Confirmation: a grounded official value beats a listing value, and a disagreement between equal-rank official values
is `conflicting` (the stored value stays, the record is not promoted). Monitoring: a field whose stored value came from an
official-page confirmation is not overwritten by a listing value. Only the network, the provider and the clock are fake."""

import hashlib
import json
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.agents.discovery.agent import QueryPlanStep, run_discovery
from app.core import llm_gate
from app.data.repositories import source_repo
from app.models.scholarship import Scholarship, ScholarshipField, VerificationStatus
from app.schemas.source import SourceRegistryCreate
from app.services import record_confirmation as rc
from app.services.classify import ClassifiedScholarshipFields
from app.tools.api_connector import ApiConnectorOutput
from app.tools.listing_fetch import ListingFetchOutput
from tests.alert_helpers import build_monitor_env, cand
from tests.services.confirmation_world import DEADLINE_SENTENCE, NOW, World, close_world

NO_CLASSIFICATION = ClassifiedScholarshipFields(
    degree_level=None, degree_level_confidence="unknown", funding_status=None, funding_status_confidence="unknown",
    provider_type=None, provider_type_confidence="unknown", country=None, country_confidence="unknown",
    field=None, field_confidence="unknown",
)
FROZEN = datetime(2026, 12, 6, 9, 0, tzinfo=timezone.utc)


class AllowGate:
    def acquire(self, request_type, priority):
        return None

    def report_provider_error(self, request_type, error):
        return None


@pytest.fixture(autouse=True)
def _gate():
    llm_gate.install_gate(AllowGate())
    yield
    llm_gate.install_gate(None)
    close_world()


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


def _no_model_decides(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("no model may decide a conflict")

    monkeypatch.setattr("app.core.llm.generate_text", boom)


def _discover(user, monkeypatch, plan_sources, records):
    monkeypatch.setattr("app.api.discovery._has_discovery_criteria", lambda profile: True)
    monkeypatch.setattr("app.workflows.ingestion.graph.classify_service.classify_candidate", lambda text: NO_CLASSIFICATION)
    real = __import__("app.services.dedup", fromlist=["find_duplicate"]).find_duplicate
    monkeypatch.setattr(
        "app.workflows.ingestion.graph.dedup_service.find_duplicate",
        lambda candidate, existing, **kw: real(candidate, existing, embed=lambda text: [1.0, 0.0], similarity_threshold=2.0),
    )
    plan = [QueryPlanStep("country", f"Q{n}", sid, "api", "api") for n, sid in enumerate(plan_sources)]
    monkeypatch.setattr("app.agents.discovery.agent.build_query_plan", lambda db, profile: plan)

    def with_fakes(db, profile, **kwargs):
        def fetch_api(db_arg, source_id, query):
            return ApiConnectorOutput(source_id=source_id, query=query, status="ok", records=[dict(r) for r in records[source_id]])

        def listing(_db, source_id, _url):
            return ListingFetchOutput(source_id=source_id, status="ok", candidates=[])

        profile = SimpleNamespace(target_countries=["Germany"], target_fields=[], target_degree_level=None, nationality=None)
        return run_discovery(db, profile, fetch_api=fetch_api, listing_fetch=listing)

    monkeypatch.setattr("app.api.discovery.run_discovery", with_fakes)
    response = user["client"].post("/discovery", headers=user["headers"])
    assert response.status_code == 200, response.text


def _two_sources(session, tag):
    out = []
    for label in ("a", "b"):
        out.append(
            source_repo.upsert_source_by_domain(
                session,
                SourceRegistryCreate(
                    name=f"Conflict {label}", source_type="api", official_status="official", domain=f"conflict-{label}-{tag}.example.com",
                    access_method="api", reliability_level="high", status="active", discovery_role=True, country="Germany",
                ),
            )
        )
    session.commit()
    return out


def _fields(session, record_id):
    session.expire_all()
    return {f.key: f for f in session.execute(select(ScholarshipField).where(ScholarshipField.scholarship_id == record_id)).scalars()}


# -- ingestion --------------------------------------------------------------------------------------------------------------


def test_discovery_two_disagreeing_sources_go_through_the_policy_the_newer_wins(authed_user, session, monkeypatch):
    _no_model_decides(monkeypatch)
    tag = uuid.uuid4().hex[:6]
    one, two = _two_sources(session, tag)
    name = f"Policy Fund {tag}"
    raw = {"name": name, "provider": "Policy Org"}
    _discover(authed_user, monkeypatch, [one.id, two.id], {one.id: [{**raw, "deadline": "2027-03-01"}], two.id: [{**raw, "deadline": "2027-04-01"}]})
    [record] = session.execute(select(Scholarship).where(Scholarship.name == name)).scalars().all()
    deadline = _fields(session, record.id)["deadline"]
    assert deadline.value == "2027-04-01" and deadline.value_status == "known"  # recency decided: the second source is newer
    assert record.verification_status != VerificationStatus.CONFLICTING


def test_discovery_equal_rank_disagreement_is_conflicting_with_both_values_kept(authed_user, session, monkeypatch):
    _no_model_decides(monkeypatch)
    tag = uuid.uuid4().hex[:6]
    one, two = _two_sources(session, tag)
    name = f"Tie Policy {tag}"
    raw = {"name": name, "provider": "Policy Org"}

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return FROZEN

    monkeypatch.setattr("app.workflows.ingestion.graph.datetime", Frozen)
    _discover(authed_user, monkeypatch, [one.id], {one.id: [{**raw, "deadline": "2027-03-01"}]})
    row = session.execute(select(Scholarship).where(Scholarship.name == name)).scalar_one()
    row.retrieved_at = FROZEN  # the stored record is exactly as recent as the new sighting
    session.commit()
    _discover(authed_user, monkeypatch, [two.id], {two.id: [{**raw, "deadline": "2027-04-01"}]})
    session.expire_all()
    [record] = session.execute(select(Scholarship).where(Scholarship.name == name)).scalars().all()
    deadline = _fields(session, record.id)["deadline"]
    assert deadline.value_status == "conflicting"
    assert sorted(v["value"] for v in deadline.value) == ["2027-03-01", "2027-04-01"]
    assert record.verification_status == VerificationStatus.CONFLICTING


def test_a_date_stored_in_the_column_does_not_conflict_with_the_same_date_as_text(authed_user, session, monkeypatch):
    _no_model_decides(monkeypatch)
    tag = uuid.uuid4().hex[:6]
    one, two = _two_sources(session, tag)
    name = f"Same Date {tag}"
    raw = {"name": name, "provider": "Policy Org", "deadline": "2027-03-01"}
    _discover(authed_user, monkeypatch, [one.id, two.id], {one.id: [raw], two.id: [dict(raw)]})
    [record] = session.execute(select(Scholarship).where(Scholarship.name == name)).scalars().all()
    assert "deadline" not in _fields(session, record.id)  # no disagreement, so no resolution row
    assert record.verification_status != VerificationStatus.CONFLICTING


# -- confirmation -----------------------------------------------------------------------------------------------------------


def _drain(world):
    return rc.drain_record_confirmation(world.session, now=NOW, fetch=world.fetch, sleep=world.sleep)


def test_confirmation_a_grounded_official_value_beats_a_listing_value(session, monkeypatch):
    world = World(session, monkeypatch)
    [record] = world.records
    record.deadline = date(2027, 6, 30)  # what the listing said
    session.commit()
    _drain(world)
    refreshed = world.refresh(record)
    assert refreshed.deadline == date(2027, 1, 15) and refreshed.verification_status == VerificationStatus.VERIFIED
    assert _fields(session, record.id)["deadline"].value_status == "known"


def test_confirmation_equal_rank_official_disagreement_is_conflicting(session, monkeypatch):
    world = World(session, monkeypatch)
    [record] = world.records
    # a value an earlier confirmation stored (a grounded quote, verified), exactly as recent as this one
    record.deadline = date(2027, 2, 1)
    record.last_verified_at = NOW
    session.add(
        ScholarshipField(
            scholarship_id=record.id, key="deadline", value="2027-02-01", value_status="known", confidence="verified",
            evidence_snippet="The application closes on 1 February 2027.", last_verified_at=NOW,
        )
    )
    session.commit()
    _drain(world)
    refreshed = world.refresh(record)
    assert refreshed.deadline == date(2027, 2, 1)  # the stored value stays: the policy would not pick a side
    assert refreshed.verification_status == VerificationStatus.CONFLICTING  # and the record is not promoted
    field = _fields(session, record.id)["deadline"]
    assert field.value_status == "conflicting"
    assert sorted(v["value"] for v in field.value) == ["2027-01-15", "2027-02-01"]


# -- monitoring -------------------------------------------------------------------------------------------------------------


def _confirmed(env, name, deadline):
    record = env.session.execute(select(Scholarship).where(Scholarship.name == name)).scalar_one()
    record.deadline = date.fromisoformat(deadline)
    env.session.add(
        ScholarshipField(
            scholarship_id=record.id, key="deadline", value=deadline, value_status="known", confidence="verified",
            evidence_snippet="The application closes.", last_verified_at=datetime.now(timezone.utc),
        )
    )
    env.session.commit()
    return record


def test_monitoring_does_not_overwrite_a_field_that_came_from_an_official_confirmation(db_session_factory, monkeypatch):
    env = build_monitor_env(db_session_factory, monkeypatch)
    try:
        source = env.make_source()
        name = env.name("Guarded")
        env.listing.by_host[source.domain] = [cand(name, deadline="2027-03-01")]
        env.run()
        record = _confirmed(env, name, "2027-05-05")  # the official page said 5 May
        env.listing.by_host[source.domain] = [cand(name, deadline="2027-09-09")]  # the listing now says something else
        run = env.run()
        env.session.refresh(record)
        assert record.deadline == date(2027, 5, 5)  # the confirmed value stands
        assert run.changes_detected == 0  # no `updated` event for a listing value that lost
        priors = [f for f in env.session.execute(select(ScholarshipField).where(ScholarshipField.scholarship_id == record.id)).scalars() if f.key == "_prior:deadline"]
        assert priors == []
    finally:
        env.session.close()


def test_monitoring_still_updates_a_field_that_came_from_a_listing(db_session_factory, monkeypatch):
    env = build_monitor_env(db_session_factory, monkeypatch)
    try:
        source = env.make_source()
        name = env.name("Open")
        env.listing.by_host[source.domain] = [cand(name, deadline="2027-03-01")]
        env.run()
        env.listing.by_host[source.domain] = [cand(name, deadline="2027-09-09")]
        run = env.run()
        record = env.session.execute(select(Scholarship).where(Scholarship.name == name)).scalar_one()
        assert record.deadline == date(2027, 9, 9) and run.changes_detected == 1  # ADR-0006: a listing may update a listing value
    finally:
        env.session.close()


def test_conflict_resolution_module_is_unchanged():
    path = Path(__file__).resolve().parents[2] / "app" / "services" / "conflict_resolution.py"
    digest = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    assert digest == "d2c3e8de60a1631a763c762af3b47acbb4b9143bb81d228b8a5cd87ac7bcde8a"  # 004 must not change the policy function (FR-VERIFY-10)
