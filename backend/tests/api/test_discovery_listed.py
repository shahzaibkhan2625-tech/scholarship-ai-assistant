"""004 T503 (FR-VERIFY-6): discovery results carry the scholarship's own status, including `listed`.

`DiscoveryResultItem.verification_status` was typed with the provenance enum while the value comes from the
scholarship, so a `listed` value would have failed response validation, and cached results read the provenance row
(always `unverified`) instead of the scholarship. Starts at `POST /discovery`; the network and the extractor are faked
through the run's own seams. Real (rolled-back) DB."""

import uuid

import pytest
from sqlalchemy import select

from app.agents.discovery.agent import QueryPlanStep
from app.core import llm_gate
from app.data.repositories import source_repo
from app.models.scholarship import Scholarship, VerificationStatus
from app.schemas.discovery import DiscoveryResultItem
from app.schemas.source import SourceRegistryCreate
from app.sources.connectors import official_fetch
from app.tools.extract_listing import ExtractedListingCandidate, ExtractListingOutput
from app.tools.web_fetch import FetchResult

from tests.api.test_monitoring_entry_points import CLASSIFIED


class _AllowGate:
    def acquire(self, request_type, priority):
        return None

    def report_provider_error(self, request_type, error):
        return None


@pytest.fixture(autouse=True)
def _gate():
    llm_gate.install_gate(_AllowGate())
    yield
    llm_gate.install_gate(None)


def test_discovery_result_item_accepts_every_scholarship_status():
    for status in VerificationStatus:
        item = DiscoveryResultItem(
            scholarship_id=uuid.uuid4(), source_id=uuid.uuid4(), source_type="gov", verification_status=status
        )
        assert item.verification_status.value == status.value
    assert "listed" in {s.value for s in VerificationStatus}


def test_post_discovery_reports_listed_for_a_record_that_a_re_sighting_made_listed(authed_user, db_session_factory, monkeypatch):
    monkeypatch.setattr("app.api.discovery._has_discovery_criteria", lambda profile: True)
    monkeypatch.setattr("app.workflows.ingestion.graph.classify_service.classify_candidate", lambda text: CLASSIFIED)
    domain = f"disc-listed-{uuid.uuid4().hex[:10]}.example.com"
    with db_session_factory() as session:
        source = source_repo.upsert_source_by_domain(
            session,
            SourceRegistryCreate(
                name="Discovery listed", source_type="gov", official_status="official", domain=domain, access_method="web",
                discovery_role=True, reliability_level="high", status="active", update_frequency="weekly",
                listing_page_url=f"https://{domain}/scholarships",
            ),
        )
        session.commit()
        source_id = source.id
    step = QueryPlanStep("country", "X", source_id, "gov", "web")
    monkeypatch.setattr("app.agents.discovery.agent.build_query_plan", lambda db, profile: [step])
    name = f"Listed Fund {uuid.uuid4().hex[:6]}"

    def fake_fetch(url, headers=None):
        return FetchResult(url=url, success=True, status_code=200, final_url=url, html=f"<html><body><p>{name}</p></body></html>")

    def extractor(html, *, source_url):
        candidate = ExtractedListingCandidate(name=name, degree_level="PhD", deadline="2027-03-01")
        return ExtractListingOutput(candidates=[candidate], accepted_count=1, rejected_count=0)

    real = official_fetch.fetch_and_extract_listing
    monkeypatch.setattr(
        "app.tools.listing_fetch.fetch_and_extract_listing",
        lambda db, sid, url=None: real(db, sid, url, fetch=fake_fetch, extract_listing=extractor),
    )
    first = authed_user["client"].post("/discovery", headers=authed_user["headers"])
    assert first.status_code == 200, first.text
    assert {item["verification_status"] for item in first.json()["results"]} == {"unverified"}

    with db_session_factory() as session:
        record = session.execute(select(Scholarship).where(Scholarship.name == name)).scalar_one()
        record.verification_status = VerificationStatus.LISTED  # what a re-sighting does (mark_confirmed_by_monitoring)
        session.commit()

    # the extraction is still fresh, so the second call answers from what is persisted: the scholarship's own status
    second = authed_user["client"].post("/discovery", headers=authed_user["headers"])
    assert second.status_code == 200, second.text
    assert "listed" in {item["verification_status"] for item in second.json()["results"]}
