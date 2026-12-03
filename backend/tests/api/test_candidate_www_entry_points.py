"""004 T482 (FR-SRC-1, FR-SRC-2, FR-PROC-1, SC-010): `www.` candidate de-duplication, tested from its entry points.

The spec's entry-point map names `POST /discovery`, `POST /monitoring/runs` (as operator), the scheduler tick and
`GET /sources/candidates`. These tests start there; only the network and the extractor are faked (the run's own
seams). Every sighting uses a changed page, because an unchanged page is skipped before candidate detection (003)."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.agents.discovery.agent import QueryPlanStep
from app.core import llm_gate
from app.data.repositories import source_repo
from app.models.source import CandidateSource
from app.schemas.source import SourceRegistryCreate
from app.scheduling import scheduler as sched_mod
from app.sources.connectors import official_fetch
from app.tools.extract_listing import ExtractedListingCandidate, ExtractListingOutput
from app.tools.web_fetch import FetchResult

# Re-used fixtures and helpers of the monitoring entry-point tests (one controllable source, fake fetch and extractor).
from tests.api.test_monitoring_entry_points import (  # noqa: F401  (fixtures are used by name)
    CLASSIFIED,
    World,
    _post,
    operator,
    shared,
    world,
)


class _AllowGate:
    def acquire(self, request_type, priority):
        return None

    def report_provider_error(self, request_type, error):
        return None


@pytest.fixture
def host():
    return f"fund-{uuid.uuid4().hex[:12]}.example.org"


@pytest.fixture(autouse=True)
def _cleanup(db_session_factory, host):
    yield
    with db_session_factory() as session:
        for row in session.query(CandidateSource).filter(CandidateSource.url.like(f"%{host}%")).all():
            session.delete(row)
        session.commit()


def _page(n: int, *hrefs: str) -> str:
    links = "".join(f'<a href="{href}">New Scholarship Fund</a>' for href in hrefs)
    return f"<html><body><ul><li>Alpha Scholarship 2027</li></ul><p>Update number {n}</p>{links}</body></html>"


def _mine(client, headers, host):
    rows = client.get("/sources/candidates", headers=headers).json()
    return [row for row in rows if host in row["url"]]


# -- POST /monitoring/runs as operator ---------------------------------------------------------------------------------


def test_route_the_same_www_link_on_three_runs_is_one_pending_candidate(operator, world, shared, host, monkeypatch):
    import app.api.monitoring as api_mod

    monkeypatch.setattr(api_mod, "SessionLocal", lambda: shared)
    for n in range(3):
        world.page = _page(n, f"https://www.{host}/apply")
        _post(operator)
        world.make_due()

    [row] = _mine(operator["client"], operator["headers"], host)
    assert row["signals"]["seen_count"] == 3  # today: three rows, each seen once


def test_route_a_listing_that_links_back_to_a_registered_www_source_proposes_nothing(
    operator, world, shared, host, db_session_factory, monkeypatch
):
    import app.api.monitoring as api_mod

    monkeypatch.setattr(api_mod, "SessionLocal", lambda: shared)
    with db_session_factory() as session:
        source = source_repo.upsert_source_by_domain(
            session,
            SourceRegistryCreate(
                name="Registered www", organization="Org", source_type="gov", official_status="official",
                domain=f"www.{host}", access_method="web", reliability_level="high", status="active",
            ),
        )
        session.commit()
        registered_id = source.id
    try:
        world.page = _page(0, f"https://{host}/scholarships", f"https://www.{host}/scholarships/2")
        _post(operator)
        assert _mine(operator["client"], operator["headers"], host) == []
    finally:
        with db_session_factory() as session:
            from app.models.source import SourceRegistry

            row = session.get(SourceRegistry, registered_id)
            if row is not None:
                session.delete(row)
            session.commit()


def test_route_a_link_to_a_subdomain_of_the_sources_own_host_proposes_nothing(operator, world, shared, monkeypatch):
    import app.api.monitoring as api_mod

    monkeypatch.setattr(api_mod, "SessionLocal", lambda: shared)
    world.page = _page(0, f"https://news.{world.domain}/scholarships")
    _post(operator)
    rows = operator["client"].get("/sources/candidates", headers=operator["headers"]).json()
    assert [r for r in rows if world.domain in r["url"]] == []


# -- the scheduler tick -------------------------------------------------------------------------------------------------


def test_tick_the_same_www_link_on_three_ticks_is_one_pending_candidate(world, host, db_session_factory):
    for n in range(3):
        world.page = _page(n, f"https://www.{host}/apply")
        sched_mod._run_scheduled_monitor()
        world.make_due()

    with db_session_factory() as session:
        rows = [c for c in source_repo.list_candidate_sources(session, status=None) if host in c.url]
    assert len(rows) == 1 and rows[0].signals["seen_count"] == 3


# -- POST /discovery ----------------------------------------------------------------------------------------------------


def test_post_discovery_called_twice_with_the_same_www_link_is_one_pending_candidate(
    authed_user, db_session_factory, host, monkeypatch
):
    llm_gate.install_gate(_AllowGate())
    try:
        monkeypatch.setattr("app.api.discovery._has_discovery_criteria", lambda profile: True)
        domain = f"disc-{uuid.uuid4().hex[:10]}.example.com"
        with db_session_factory() as session:
            source = source_repo.upsert_source_by_domain(
                session,
                SourceRegistryCreate(
                    name="Discovery www", source_type="gov", official_status="official", domain=domain,
                    access_method="web", discovery_role=True, reliability_level="high", status="active",
                    update_frequency="weekly", listing_page_url=f"https://{domain}/scholarships",
                ),
            )
            session.commit()
            source_id = source.id
        step = QueryPlanStep("country", "X", source_id, "gov", "web")
        monkeypatch.setattr("app.agents.discovery.agent.build_query_plan", lambda db, profile: [step])
        monkeypatch.setattr("app.workflows.ingestion.graph.classify_service.classify_candidate", lambda text: CLASSIFIED)

        calls = {"n": 0}

        def fake_fetch(url, headers=None):
            calls["n"] += 1
            return FetchResult(
                url=url, success=True, status_code=200, final_url=url, html=_page(calls["n"], f"https://www.{host}/apply")
            )

        def one_candidate(html, *, source_url):
            # a real candidate, so the source is not put on the 'unextractable page' back-off between the two requests
            candidate = ExtractedListingCandidate(name="Alpha Scholarship 2027", degree_level="PhD", deadline="2027-03-01")
            return ExtractListingOutput(candidates=[candidate], accepted_count=1, rejected_count=0)

        real = official_fetch.fetch_and_extract_listing
        monkeypatch.setattr(
            "app.tools.listing_fetch.fetch_and_extract_listing",
            lambda db, sid, url=None: real(db, sid, url, fetch=fake_fetch, extract_listing=one_candidate, bypass_cache=True),
        )
        for _ in range(2):
            response = authed_user["client"].post("/discovery", headers=authed_user["headers"])
            assert response.status_code == 200, response.text

        [row] = _mine(authed_user["client"], authed_user["headers"], host)
        assert row["signals"]["seen_count"] == 2
    finally:
        llm_gate.install_gate(None)
