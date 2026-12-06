"""004 T561 (FR-DATA-5, audit W-07, W-11, B-19): in-run back-off, from the entry points.

`POST /discovery` is the user-facing path: a persistently failing classifier makes it retry WITHOUT sleeping. The scheduler tick
is a scheduled caller: the same failure waits the policy delays (2 s, then 4 s), observed through the run's injected sleep.
Only the network, the provider (the classifier call) and the clock are fake."""

import time
import uuid
from types import SimpleNamespace

import pytest

from app.agents.discovery.agent import QueryPlanStep, run_discovery
from app.core import llm_gate
from app.data.repositories import source_repo
from app.schemas.source import SourceRegistryCreate
from app.scheduling import scheduler as sched_mod
from app.tools.api_connector import ApiConnectorOutput
from app.tools.listing_fetch import ListingFetchOutput
from app.workflows.source_monitor import graph as monitor_graph
from tests.api.test_monitoring_entry_points import shared, world  # noqa: F401  (fixtures)
from tests.services.confirmation_world import close_world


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


def _failing_classifier(monkeypatch):
    calls = {"n": 0}

    def boom(text):
        calls["n"] += 1
        raise RuntimeError("classification backend unavailable")

    monkeypatch.setattr("app.workflows.ingestion.graph.classify_service.classify_candidate", boom)
    return calls


def test_post_discovery_retries_without_ever_sleeping(authed_user, shared, monkeypatch):  # noqa: F811
    session = shared  # one session for the request and the test: the test connection nests every session in a savepoint
    tag = uuid.uuid4().hex[:6]
    source = source_repo.upsert_source_by_domain(
        session,
        SourceRegistryCreate(
            name="Backoff Route", source_type="api", official_status="official", domain=f"backoff-{tag}.example.com",
            access_method="api", reliability_level="high", status="active", discovery_role=True, country="Germany",
        ),
    )
    session.commit()
    calls = _failing_classifier(monkeypatch)
    monkeypatch.setattr("app.api.discovery._has_discovery_criteria", lambda profile: True)
    monkeypatch.setattr("app.agents.discovery.agent.build_query_plan", lambda db, profile: [QueryPlanStep("country", "Q", source.id, "api", "api")])
    waits = []
    monkeypatch.setattr(time, "sleep", lambda seconds: waits.append(seconds))

    def with_fakes(db, profile, **kwargs):
        def fetch_api(db_arg, source_id, query):
            return ApiConnectorOutput(source_id=source_id, query=query, status="ok", records=[{"name": f"Backoff Fund {tag}"}])

        def listing(_db, source_id, _url):
            return ListingFetchOutput(source_id=source_id, status="ok", candidates=[])

        profile = SimpleNamespace(target_countries=["Germany"], target_fields=[], target_degree_level=None, nationality=None)
        return run_discovery(db, profile, fetch_api=fetch_api, listing_fetch=listing)

    monkeypatch.setattr("app.api.discovery.run_discovery", with_fakes)
    response = authed_user["client"].post("/discovery", headers=authed_user["headers"])
    assert response.status_code == 200, response.text
    assert calls["n"] == 3  # the retry policy ran
    assert waits == []  # and the request thread never waited


def test_the_scheduler_tick_waits_the_policy_delays_between_tries(world, monkeypatch):  # noqa: F811
    calls = _failing_classifier(monkeypatch)
    slept = []

    def seamed(db, **kwargs):
        from app.workflows.source_monitor.graph import _run_source_monitor

        return _run_source_monitor(
            db, **kwargs, fetch=world.fetch, extract_listing=world.extract, sleep=slept.append, now=lambda: world.t
        )

    monkeypatch.setattr(monitor_graph, "run_source_monitor", seamed)
    sched_mod._run_scheduled_monitor()
    assert world.extractions == 1 and calls["n"] == 3
    assert slept == [2.0, 4.0]  # the monitor passed the run's sleep to ingestion, so the retries really waited
