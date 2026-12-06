"""004 T549 (FR-DATA-2, audit P4-NZ-1, P4-NZ-2): the funding a page states is the funding the record keeps.

Through `POST /discovery` and `POST /scholarships/match-url` the stored row keeps the stated `funding_status` (the classifier
only fills a gap), and the next monitoring run does not report a spurious `funding changed` event for it. Only the network,
the provider and the classifier result are fake."""

import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from sqlalchemy import select

from app.agents.discovery.agent import run_discovery
from app.core import llm_gate
from app.data.repositories import source_repo
from app.models.scholarship import FundingStatus, Scholarship
from app.schemas.source import SourceRegistryCreate
from app.services.classify import ClassifiedScholarshipFields
from app.tools.api_connector import ApiConnectorOutput
from app.tools.extract_requirements import ExtractedScholarshipData
from app.tools.listing_fetch import ListingFetchOutput
from app.tools.web_fetch import FetchResult
from tests.alert_helpers import FUTURE, build_monitor_env, cand
from tests.services.confirmation_world import close_world

CLASSIFIER_SAYS_FULL = ClassifiedScholarshipFields(
    degree_level=None, degree_level_confidence="unknown", funding_status="fully_funded", funding_status_confidence="inferred",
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


def test_discovery_keeps_the_funding_the_page_stated(authed_user, db_session_factory, monkeypatch):
    session = db_session_factory()
    tag = uuid.uuid4().hex[:6]
    stated, silent = f"Stated Fund {tag}", f"Silent Fund {tag}"
    monkeypatch.setattr("app.api.discovery._has_discovery_criteria", lambda profile: True)
    monkeypatch.setattr("app.workflows.ingestion.graph.classify_service.classify_candidate", lambda text: CLASSIFIER_SAYS_FULL)
    source_repo.upsert_source_by_domain(
        session,
        SourceRegistryCreate(
            name="Funding Route", source_type="api", official_status="official", domain=f"funding-{tag}.example.com",
            access_method="api", reliability_level="high", status="active", discovery_role=True, country="Germany",
        ),
    )
    session.commit()

    def with_fakes(db, profile, **kwargs):
        def fetch_api(db_arg, source_id, query):
            raw = [
                {"name": stated, "funding_status": "partially_funded", "deadline": FUTURE},
                {"name": silent, "funding_status": "unknown", "deadline": FUTURE},  # the extractor default: not stated
            ] if query == "Germany" else []
            return ApiConnectorOutput(source_id=source_id, query=query, status="ok", records=raw)

        def listing(_db, source_id, _url):
            return ListingFetchOutput(source_id=source_id, status="ok", candidates=[])

        fake_profile = SimpleNamespace(target_countries=["Germany"], target_fields=[], target_degree_level=None, nationality=None)
        return run_discovery(db, fake_profile, fetch_api=fetch_api, listing_fetch=listing)

    monkeypatch.setattr("app.api.discovery.run_discovery", with_fakes)
    response = authed_user["client"].post("/discovery", headers=authed_user["headers"])
    assert response.status_code == 200, response.text
    session.expire_all()
    rows = {r.name: r for r in session.execute(select(Scholarship).where(Scholarship.name.in_([stated, silent]))).scalars()}
    assert rows[stated].funding_status == FundingStatus.PARTIALLY_FUNDED  # the page value, not the classifier value
    assert rows[silent].funding_status == FundingStatus.FULLY_FUNDED  # a silent page leaves the classifier to fill the gap
    session.close()


def test_match_url_keeps_the_funding_the_page_stated(authed_user, db_session_factory):
    url = f"https://example.test/{uuid.uuid4().hex}"
    name = f"Url Funding {uuid.uuid4().hex[:6]}"
    extracted = ExtractedScholarshipData(name=name, funding_status="tuition_only")
    with (
        patch("app.workflows.url_match.graph.fetch_url", return_value=FetchResult(url=url, success=True, status_code=200, html="<html><body>page</body></html>")),
        patch("app.workflows.url_match.graph.extract_requirements_from_page", return_value=extracted),
        patch("app.workflows.url_match.graph.ingest_html_page", return_value=0),
    ):
        response = authed_user["client"].post("/scholarships/match-url", headers=authed_user["headers"], json={"url": url})
    assert response.status_code == 200, response.text
    session = db_session_factory()
    assert session.execute(select(Scholarship).where(Scholarship.name == name)).scalar_one().funding_status == FundingStatus.TUITION_ONLY
    session.close()


def test_the_next_monitoring_run_reports_no_funding_change_for_an_unchanged_listing(db_session_factory, monkeypatch):
    env = build_monitor_env(db_session_factory, monkeypatch)  # its classifier fake says fully_funded
    try:
        source = env.make_source()
        name = env.name("Kept")
        env.listing.by_host[source.domain] = [cand(name, funding_status="partially_funded")]
        first = env.run()
        assert first.changes_detected == 1  # the new record itself
        second = env.run()  # the same listing again
        assert second.changes_detected == 0  # was 1: the stored value was the classifier value, so the page looked changed
        stored = env.session.execute(select(Scholarship).where(Scholarship.name == name)).scalar_one()
        assert stored.funding_status == FundingStatus.PARTIALLY_FUNDED
    finally:
        env.session.close()
