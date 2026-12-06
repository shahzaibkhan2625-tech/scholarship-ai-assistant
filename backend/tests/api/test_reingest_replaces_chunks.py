"""004 T568 (FR-INDEX-2, audit R-05, SC-007): re-ingesting a page replaces its chunks, from the entry points.

`POST /scholarships/match-url` called twice with the same URL leaves one ingest worth of points (the same URL is the same
record and the same page). `POST /discovery` called twice stores no chunks at all: a listing sighting is not the own page of a
record (deviation D-2; only the confirmation step indexes). Only the network, the extractor, the embedding provider, the gate
and Qdrant are fake."""

import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.agents.discovery.agent import QueryPlanStep, run_discovery
from app.core import llm, llm_gate
from app.data.repositories import source_repo
from app.data.vectors import qdrant_client
from app.schemas.source import SourceRegistryCreate
from app.services.classify import ClassifiedScholarshipFields
from app.tools.api_connector import ApiConnectorOutput
from app.tools.extract_requirements import ExtractedScholarshipData
from app.tools.listing_fetch import ListingFetchOutput
from app.tools.web_fetch import FetchResult
from tests.api.test_monitoring_entry_points import shared  # noqa: F401  (fixture)
from tests.qdrant_fake import FakeEmbedProvider, FakeQdrant

PAGE = "<html><body><p>" + " ".join(f"word{n}" for n in range(500)) + "</p></body></html>"


class AllowGate:
    def acquire(self, request_type, priority):
        return None

    def report_provider_error(self, request_type, error):
        return None


@pytest.fixture
def vector_world(monkeypatch):
    qdrant, provider = FakeQdrant(), FakeEmbedProvider()
    monkeypatch.setattr(qdrant_client, "get_qdrant_client", lambda: qdrant)
    monkeypatch.setattr(llm, "get_gemini_client", lambda: provider)
    llm_gate.install_gate(AllowGate())
    yield SimpleNamespace(qdrant=qdrant, provider=provider)
    llm_gate.install_gate(None)


def _match_url(user, url):
    extracted = ExtractedScholarshipData(name="Reingest Fund", degree_level="MS", country="Germany")
    with (
        patch("app.workflows.url_match.graph.fetch_url", return_value=FetchResult(url=url, success=True, status_code=200, html=PAGE)),
        patch("app.workflows.url_match.graph.extract_requirements_from_page", return_value=extracted),
    ):
        response = user["client"].post("/scholarships/match-url", headers=user["headers"], json={"url": url})
    assert response.status_code == 200, response.text
    return response.json()["scholarship_id"]


def test_match_url_twice_leaves_one_ingests_worth_of_points(authed_user, vector_world):
    url = f"https://example.test/{uuid.uuid4().hex}"
    sid = _match_url(authed_user, url)
    one = len(vector_world.qdrant.payloads(scholarship_id=sid))
    assert one > 1
    assert _match_url(authed_user, url) == sid
    points = vector_world.qdrant.payloads(scholarship_id=sid)
    assert len(points) == one  # BR-04: two ingests used to leave four ids
    assert len({p["generation"] for p in points}) == 1


def test_discovery_twice_stores_no_chunks(authed_user, shared, monkeypatch, vector_world):  # noqa: F811
    session = shared  # one session for the request and the test (the test connection nests every session in a savepoint)
    tag = uuid.uuid4().hex[:6]
    source = source_repo.upsert_source_by_domain(
        session,
        SourceRegistryCreate(
            name="Reingest Route", source_type="api", official_status="official", domain=f"reingest-{tag}.example.com",
            access_method="api", reliability_level="high", status="active", discovery_role=True, country="Germany",
        ),
    )
    session.commit()
    no_class = ClassifiedScholarshipFields(
        degree_level=None, degree_level_confidence="unknown", funding_status=None, funding_status_confidence="unknown",
        provider_type=None, provider_type_confidence="unknown", country=None, country_confidence="unknown", field=None, field_confidence="unknown",
    )
    monkeypatch.setattr("app.api.discovery._has_discovery_criteria", lambda profile: True)
    monkeypatch.setattr("app.workflows.ingestion.graph.classify_service.classify_candidate", lambda text: no_class)
    monkeypatch.setattr("app.agents.discovery.agent.build_query_plan", lambda db, profile: [QueryPlanStep("country", "Q", source.id, "api", "api")])

    def with_fakes(db, profile, **kwargs):
        def fetch_api(db_arg, source_id, query):
            return ApiConnectorOutput(source_id=source_id, query=query, status="ok", records=[{"name": f"Listed Fund {tag}"}])

        def listing(_db, source_id, _url):
            return ListingFetchOutput(source_id=source_id, status="ok", candidates=[])

        profile = SimpleNamespace(target_countries=["Germany"], target_fields=[], target_degree_level=None, nationality=None)
        return run_discovery(db, profile, fetch_api=fetch_api, listing_fetch=listing)

    monkeypatch.setattr("app.api.discovery.run_discovery", with_fakes)
    for _ in range(2):
        assert authed_user["client"].post("/discovery", headers=authed_user["headers"]).status_code == 200
    assert vector_world.qdrant.points == {} and vector_world.provider.batches == []
