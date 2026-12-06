"""004 T555 (FR-DATA-4, audit S-04, SM-08, OQ-7): one scholarship, one record, from the entry points.

`POST /discovery` called with the same scholarship from two query steps stores one record (the shared name key plus the
(name, provider) or name-within-source rule); a vector near-duplicate gets a `_possible_duplicate_of` marker and is never
merged; the monitoring run emits a `new` event, and counts a change, only for a record that was really created. Only the
network, the provider (embeddings) and the classifier result are fake."""

import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.agents.discovery.agent import QueryPlanStep, run_discovery
from app.core import llm_gate
from app.data.repositories import source_repo
from app.models.scholarship import Scholarship, ScholarshipField
from app.models.source import ScholarshipSource
from app.schemas.source import SourceRegistryCreate
from app.services import dedup as dedup_service
from app.services.classify import ClassifiedScholarshipFields
from app.tools.api_connector import ApiConnectorOutput
from app.tools.listing_fetch import ListingFetchOutput
from tests.alert_helpers import FUTURE, build_monitor_env, cand
from tests.services.confirmation_world import close_world

NO_CLASSIFICATION = ClassifiedScholarshipFields(
    degree_level=None, degree_level_confidence="unknown", funding_status=None, funding_status_confidence="unknown",
    provider_type=None, provider_type_confidence="unknown", country=None, country_confidence="unknown",
    field=None, field_confidence="unknown",
)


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


def _api_source(session, tag, label):
    return source_repo.upsert_source_by_domain(
        session,
        SourceRegistryCreate(
            name=f"One Record {label}", source_type="api", official_status="official", domain=f"one-{label}-{tag}.example.com",
            access_method="api", reliability_level="high", status="active", discovery_role=True, country="Germany",
        ),
    )


def _discover(user, session, monkeypatch, steps_by_source, records, *, near_duplicates=False):
    """POST /discovery with one query step per entry of `steps_by_source` (source ids); `records` maps source id -> raw dicts."""
    monkeypatch.setattr("app.api.discovery._has_discovery_criteria", lambda profile: True)
    monkeypatch.setattr("app.workflows.ingestion.graph.classify_service.classify_candidate", lambda text: NO_CLASSIFICATION)
    real = dedup_service.find_duplicate
    # the provider (embeddings) is the fake: by default nothing is similar, with `near_duplicates` everything is
    monkeypatch.setattr(
        "app.workflows.ingestion.graph.dedup_service.find_duplicate",
        lambda candidate, existing, **kw: real(candidate, existing, embed=lambda text: [1.0, 0.0], similarity_threshold=0.9 if near_duplicates else 2.0),
    )
    plan = [QueryPlanStep("country", f"Q{n}", sid, "api", "api") for n, sid in enumerate(steps_by_source)]
    monkeypatch.setattr("app.agents.discovery.agent.build_query_plan", lambda db, profile: plan)

    def with_fakes(db, profile, **kwargs):
        def fetch_api(db_arg, source_id, query):
            return ApiConnectorOutput(source_id=source_id, query=query, status="ok", records=[dict(r) for r in records[source_id]])

        def listing(_db, source_id, _url):
            return ListingFetchOutput(source_id=source_id, status="ok", candidates=[])

        fake_profile = SimpleNamespace(target_countries=["Germany"], target_fields=[], target_degree_level=None, nationality=None)
        return run_discovery(db, fake_profile, fetch_api=fetch_api, listing_fetch=listing)

    monkeypatch.setattr("app.api.discovery.run_discovery", with_fakes)
    response = user["client"].post("/discovery", headers=user["headers"])
    assert response.status_code == 200, response.text


def _rows(session, key):
    session.expire_all()
    return [r for r in session.execute(select(Scholarship)).scalars() if dedup_service_key(r.name) == key]


def dedup_service_key(name):
    from app.core.names import name_key

    return name_key(name)


def test_the_same_scholarship_from_two_query_steps_of_one_source_is_one_record(authed_user, session, monkeypatch):
    tag = uuid.uuid4().hex[:6]
    source = _api_source(session, tag, "a")
    session.commit()
    records = {source.id: [{"name": f"Alpha Fund {tag}", "deadline": FUTURE}]}  # both steps return it
    _discover(authed_user, session, monkeypatch, [source.id, source.id], records)
    assert len(_rows(session, f"alpha fund {tag}")) == 1


def test_the_same_name_written_differently_still_matches_within_a_source(authed_user, session, monkeypatch):
    tag = uuid.uuid4().hex[:6]
    source = _api_source(session, tag, "b")
    session.commit()
    records = {source.id: [{"name": f"Ålpha  FUND {tag}!", "deadline": FUTURE}, {"name": f"alpha fund {tag}", "deadline": FUTURE}]}
    _discover(authed_user, session, monkeypatch, [source.id], records)
    assert len(_rows(session, f"alpha fund {tag}")) == 1


def test_two_sources_with_the_same_provider_give_one_record(authed_user, session, monkeypatch):
    tag = uuid.uuid4().hex[:6]
    one, two = _api_source(session, tag, "c"), _api_source(session, tag, "d")
    session.commit()
    raw = {"name": f"Beta Fund {tag}", "provider": "Example Foundation", "deadline": FUTURE}
    _discover(authed_user, session, monkeypatch, [one.id, two.id], {one.id: [raw], two.id: [{**raw, "provider": "example foundation"}]})
    [record] = _rows(session, f"beta fund {tag}")
    links = session.execute(select(ScholarshipSource).where(ScholarshipSource.scholarship_id == record.id)).scalars().all()
    assert len(links) == 2  # both sources are provenance of the one record


def test_two_sources_with_different_providers_stay_two_records(authed_user, session, monkeypatch):
    tag = uuid.uuid4().hex[:6]
    one, two = _api_source(session, tag, "e"), _api_source(session, tag, "f")
    session.commit()
    _discover(
        authed_user, session, monkeypatch, [one.id, two.id],
        {one.id: [{"name": f"Gamma Fund {tag}", "provider": "Org One"}], two.id: [{"name": f"Gamma Fund {tag}", "provider": "Org Two"}]},
    )
    assert len(_rows(session, f"gamma fund {tag}")) == 2


def test_two_sources_without_a_provider_stay_two_records(authed_user, session, monkeypatch):
    tag = uuid.uuid4().hex[:6]
    one, two = _api_source(session, tag, "g"), _api_source(session, tag, "h")
    session.commit()
    _discover(authed_user, session, monkeypatch, [one.id, two.id], {one.id: [{"name": f"Delta Fund {tag}"}], two.id: [{"name": f"Delta Fund {tag}"}]})
    assert len(_rows(session, f"delta fund {tag}")) == 2  # nothing tells them apart, and nothing is guessed


def test_a_vector_near_duplicate_is_marked_not_merged(authed_user, session, monkeypatch):
    tag = uuid.uuid4().hex[:6]
    one, two = _api_source(session, tag, "i"), _api_source(session, tag, "j")
    session.commit()
    name = f"Epsilon Research Grant {tag}"
    # same name, different providers: not the same by key, so the vector step is asked; the fake says "near duplicate"
    _discover(
        authed_user, session, monkeypatch, [one.id, two.id],
        {one.id: [{"name": name, "provider": "Org One"}], two.id: [{"name": name, "provider": "Org Two"}]}, near_duplicates=True,
    )
    session.expire_all()
    rows = session.execute(select(Scholarship).where(Scholarship.name == name)).scalars().all()
    assert len(rows) == 2  # never merged by similarity
    markers = session.execute(
        select(ScholarshipField).where(ScholarshipField.scholarship_id.in_([r.id for r in rows]), ScholarshipField.key == "_possible_duplicate_of")
    ).scalars().all()
    [marker] = markers  # exactly one record is marked: the one stored second
    other = next(r for r in rows if r.id != marker.scholarship_id)
    assert marker.value["scholarship_id"] == str(other.id)  # and it points at the other one


def test_the_monitor_counts_and_announces_only_a_record_that_was_created(db_session_factory, monkeypatch):
    env = build_monitor_env(db_session_factory, monkeypatch)
    try:
        one, two = env.make_source("one"), env.make_source("two")
        name = env.name("Shared")
        env.listing.by_host[one.domain] = [cand(name, provider="Same Org")]
        env.listing.by_host[two.domain] = [cand(name, provider="same org")]
        run = env.run()
        assert run.changes_detected == 1  # one record created; the second source only added provenance (was 2)
        rows = env.session.execute(select(Scholarship).where(Scholarship.name == name)).scalars().all()
        assert len(rows) == 1
    finally:
        env.session.close()
