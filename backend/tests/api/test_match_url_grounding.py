"""004 T536 (FR-VERIFY-8, FR-VERIFY-9, SC-003; audit T-07, RD-02, B-79): `POST /scholarships/match-url` no longer copies the
extraction model's own labels into the stored requirements.

Each stored requirement's `confidence` is set by the grounding check: `verified` only when its quote is re-found in the
fetched page (and its value is in the quote), otherwise `inferred`, and `value_status` is `unknown` when there is no
quote. The stored record is still `unverified`, and the response shape is unchanged. Only the network and the extractor
are faked (the workflow's own seams)."""

import uuid
from datetime import date, timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import select

from app.models.requirement import Requirement
from app.models.scholarship import Scholarship, VerificationStatus
from app.tools.extract_requirements import ExtractedFundingDetails, ExtractedRequirement, ExtractedScholarshipData
from app.tools.web_fetch import FetchResult

FUTURE = (date.today() + timedelta(days=90)).isoformat()
PAGE = (
    "<html><body><h1>Url Fund</h1><p>Applicants need a minimum GPA of 3.0 and must be citizens of Pakistan.</p>"
    "<p>The scholarship covers tuition fees in full.</p></body></html>"
)


def _extracted(requirements, funding=None) -> ExtractedScholarshipData:
    return ExtractedScholarshipData(
        name="Url Fund", provider="Test University", country="Germany", field="Computer Science", degree_level="MS",
        funding_status="fully_funded", official_application_url="https://example.test/apply", deadline=FUTURE,
        requirements=requirements, funding_details=funding,
    )


def _match_url(user, extracted, html=PAGE):
    url = f"https://example.test/{uuid.uuid4().hex}"
    with (
        patch("app.workflows.url_match.graph.fetch_url", return_value=FetchResult(url=url, success=True, status_code=200, html=html)),
        patch("app.workflows.url_match.graph.extract_requirements_from_page", return_value=extracted),
        patch("app.workflows.url_match.graph.ingest_html_page", return_value=0),
    ):
        response = user["client"].post("/scholarships/match-url", headers=user["headers"], json={"url": url})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def rows(db_session_factory):
    def _rows(scholarship_id):
        with db_session_factory() as session:
            record = session.get(Scholarship, uuid.UUID(scholarship_id))
            requirements = {r.key: r for r in session.execute(select(Requirement).where(Requirement.scholarship_id == record.id)).scalars()}
            funding = record.funding_details
            session.expunge_all()
            return record, requirements, funding

    return _rows


def _req(key, value, evidence, category="gpa", **labels):
    return ExtractedRequirement(category=category, key=key, value=value, mandatory=True, evidence=evidence,
                                value_status=labels.get("value_status", "known"), confidence=labels.get("confidence", "verified"))


def test_a_requirement_whose_quote_is_on_the_page_is_verified_with_its_evidence(authed_user, rows):
    body = _match_url(authed_user, _extracted([_req("min_gpa", 3.0, "minimum GPA of 3.0")]))
    record, requirements, _ = rows(body["scholarship_id"])
    gpa = requirements["min_gpa"]
    assert (gpa.value_status, gpa.confidence) == ("known", "verified")
    assert gpa.evidence_snippet == "minimum GPA of 3.0"


def test_a_label_the_model_gave_itself_is_not_trusted(authed_user, rows):
    liar = _req("min_gpa", 3.9, "minimum GPA of 3.9", value_status="known", confidence="verified")  # not on the page
    no_quote = _req("nationality", "Pakistan", None, category="nationality", value_status="known", confidence="verified")
    body = _match_url(authed_user, _extracted([liar, no_quote]))
    _, requirements, _ = rows(body["scholarship_id"])
    assert (requirements["min_gpa"].value_status, requirements["min_gpa"].confidence) == ("unknown", "inferred")
    assert requirements["min_gpa"].evidence_snippet is None
    assert (requirements["nationality"].value_status, requirements["nationality"].confidence) == ("unknown", "inferred")
    assert requirements["nationality"].evidence_snippet is None


def test_the_stored_record_stays_unverified_even_when_every_requirement_is_grounded(authed_user, rows):
    body = _match_url(authed_user, _extracted([
        _req("min_gpa", 3.0, "minimum GPA of 3.0"),
        _req("nationality", "Pakistan", "citizens of Pakistan", category="nationality"),
    ]))
    record, _, _ = rows(body["scholarship_id"])
    assert record.verification_status == VerificationStatus.UNVERIFIED  # only the confirmation step can verify (ADR-0017)
    assert body["verdict"]["record_status"] == "unverified"


def test_funding_details_are_graded_by_the_same_check(authed_user, rows):
    grounded = ExtractedFundingDetails(tuition_coverage="full", evidence="covers tuition fees in full", value_status="known", confidence="verified")
    body = _match_url(authed_user, _extracted([], funding=grounded))
    _, _, funding = rows(body["scholarship_id"])
    assert (funding.value_status, funding.confidence, funding.evidence_snippet) == ("known", "verified", "covers tuition fees in full")

    ungrounded = ExtractedFundingDetails(tuition_coverage="full", evidence="covers flights", value_status="known", confidence="verified")
    body = _match_url(authed_user, _extracted([], funding=ungrounded))
    _, _, funding = rows(body["scholarship_id"])
    assert (funding.value_status, funding.confidence, funding.evidence_snippet) == ("unknown", "inferred", None)
    assert funding.tuition_coverage == "full"  # the value is still kept, as before: only its label is no longer trusted


def test_the_response_shape_is_unchanged(authed_user):
    body = _match_url(authed_user, _extracted([_req("min_gpa", 3.0, "minimum GPA of 3.0")]))
    assert set(body) == {"scholarship_id", "official_source", "verdict"}
    verdict_keys = {
        "scholarship_id", "eligibility_verdict", "match_strength", "hard_constraints", "soft_preferences", "exclusions_triggered",
        "matched_criteria", "failed_criteria", "missing_information", "unverified_criteria", "required_documents",
        "remaining_actions", "evidence", "record_status",
    }
    assert set(body["verdict"]) == verdict_keys


def test_an_old_shaped_extraction_without_any_quote_still_works(authed_user, rows):
    body = _match_url(authed_user, _extracted([ExtractedRequirement(category="gpa", key="min_gpa", value=3.0, value_status="known", confidence="verified")]))
    _, requirements, _ = rows(body["scholarship_id"])
    assert requirements["min_gpa"].confidence == "inferred" and requirements["min_gpa"].value_status == "unknown"


def test_the_page_text_the_extractor_saw_is_the_text_the_quotes_are_checked_against(authed_user, rows):
    html = "<html><body><script>var gpa = 'minimum GPA of 3.0';</script><p>Nothing about grades here.</p></body></html>"
    body = _match_url(authed_user, _extracted([_req("min_gpa", 3.0, "minimum GPA of 3.0")]), html=html)
    _, requirements, _ = rows(body["scholarship_id"])
    assert requirements["min_gpa"].confidence == "inferred"  # script text is not page text
