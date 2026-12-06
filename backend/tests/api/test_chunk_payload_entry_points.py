"""004 T569 (FR-INDEX-3, audit R-01, SC-008): the stored chunk payload carries the metadata of the record, from the entry points.

Through `POST /scholarships/match-url` the stored payload holds `section_type`, the `degree_level` of the record and its
`country` (the single code, or null when there is not exactly one). The confirmation step (the only other indexer; deviation
D-2) is covered in `test_discovered_records_indexed.py`."""

import uuid
from unittest.mock import patch

import pytest

from app.core import llm, llm_gate
from app.data.vectors import qdrant_client
from app.tools.extract_requirements import ExtractedScholarshipData
from app.tools.web_fetch import FetchResult
from tests.qdrant_fake import FakeEmbedProvider, FakeQdrant

PAGE = (
    "<html><body><p>Eligibility: applicants must hold a Bachelor degree.</p>"
    "<p>The award covers tuition and a monthly stipend.</p><p>The deadline is 15 January 2027.</p></body></html>"
)


class AllowGate:
    def acquire(self, request_type, priority):
        return None

    def report_provider_error(self, request_type, error):
        return None


@pytest.fixture
def vectors(monkeypatch):
    qdrant = FakeQdrant()
    monkeypatch.setattr(qdrant_client, "get_qdrant_client", lambda: qdrant)
    monkeypatch.setattr(llm, "get_gemini_client", lambda: FakeEmbedProvider())
    llm_gate.install_gate(AllowGate())
    yield qdrant
    llm_gate.install_gate(None)


def _match_url(user, country, degree="PhD"):
    url = f"https://example.test/{uuid.uuid4().hex}"
    extracted = ExtractedScholarshipData(name=f"Payload Fund {uuid.uuid4().hex[:6]}", degree_level=degree, country=country)
    with (
        patch("app.workflows.url_match.graph.fetch_url", return_value=FetchResult(url=url, success=True, status_code=200, html=PAGE)),
        patch("app.workflows.url_match.graph.extract_requirements_from_page", return_value=extracted),
    ):
        response = user["client"].post("/scholarships/match-url", headers=user["headers"], json={"url": url})
    assert response.status_code == 200, response.text
    return response.json()["scholarship_id"], url


def test_the_payload_has_the_text_the_url_the_time_and_the_metadata(authed_user, vectors):
    sid, url = _match_url(authed_user, "Germany")
    [payload] = vectors.payloads(scholarship_id=sid)
    assert payload["source_url"] == url and payload["text"] and payload["retrieved_at"]
    assert payload["degree_level"] == "PhD" and payload["country"] == "DE"
    assert payload["section_type"] == "eligibility"  # the first table entry that matches the chunk
    assert payload["generation"] and payload["ingested_at"]


def test_a_record_with_two_countries_has_a_null_country_in_the_payload(authed_user, vectors):
    sid, _ = _match_url(authed_user, "Germany, France")
    [payload] = vectors.payloads(scholarship_id=sid)
    assert payload.get("country") is None  # absent: unknown (real Qdrant keeps no None values)


def test_a_record_without_a_degree_level_has_it_null(authed_user, vectors):
    sid, _ = _match_url(authed_user, "France", degree=None)
    [payload] = vectors.payloads(scholarship_id=sid)
    assert payload.get("degree_level") is None and payload["country"] == "FR"  # absent: unknown
