"""004 T505 (FR-VERIFY-6, constitution Principle II): the match verdict carries the record's status.

Starts at `POST /scholarships/{id}/match`, `GET /matches` and `POST /scholarships/match-url`. For a record that is not
`verified`, every criterion decided from a stored field of that record is listed in `unverified_criteria`; the verdict
itself, the hard-constraint outcomes and the ranking are unchanged (a golden comparison of a `verified` and a `listed`
copy of the same record). Only the network and the extractor are faked. Real (rolled-back) DB."""

import uuid
from datetime import date, timedelta
from unittest.mock import patch

import pytest

from app.data.repositories import scholarship_repo
from app.models.requirement import Requirement, RequirementCategory
from app.models.scholarship import LifecycleStatus, Scholarship, VerificationStatus
from app.tools.extract_requirements import ExtractedRequirement, ExtractedScholarshipData
from app.tools.web_fetch import FetchResult

FUTURE = date.today() + timedelta(days=90)
GOLDEN_IGNORED = {"scholarship_id", "record_status", "unverified_criteria"}


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


def _record(session, status: VerificationStatus) -> Scholarship:
    row = Scholarship(
        name=f"Match4 {uuid.uuid4().hex[:8]}", official_scholarship_url=f"https://match4.example.test/{uuid.uuid4().hex}",
        provider="Test University", country="Germany", deadline=FUTURE,
        verification_status=status, lifecycle_status=LifecycleStatus.UNVERIFIED,
    )
    row.requirements.append(
        Requirement(category=RequirementCategory.GPA, key="min_gpa", value=3.0, mandatory=True, value_status="known", confidence="verified")
    )
    return scholarship_repo.create(session, row)


def _match(user, scholarship_id):
    response = user["client"].post(f"/scholarships/{scholarship_id}/match", headers=user["headers"])
    assert response.status_code == 200, response.text
    return response.json()


def _decided(body) -> set[str]:
    return {o["criterion"] for o in [*body["hard_constraints"], *body["soft_preferences"]] if o["result"] != "unknown"}


def test_a_verified_record_reports_its_status_and_only_unknown_criteria_as_unverified(authed_user, session):
    authed_user["client"].put("/profile", headers=authed_user["headers"], json={"nationality": "Pakistani"})
    body = _match(authed_user, _record(session, VerificationStatus.VERIFIED).id)
    assert body["record_status"] == "verified"
    unknown = {o["criterion"] for o in [*body["hard_constraints"], *body["soft_preferences"]] if o["result"] == "unknown"}
    assert set(body["unverified_criteria"]) == unknown


@pytest.mark.parametrize("status", [VerificationStatus.LISTED, VerificationStatus.UNVERIFIED, VerificationStatus.CONFLICTING])
def test_a_record_that_is_not_verified_lists_every_decided_criterion_as_unverified(authed_user, session, status):
    authed_user["client"].put("/profile", headers=authed_user["headers"], json={"nationality": "Pakistani"})
    body = _match(authed_user, _record(session, status).id)
    assert body["record_status"] == status.value
    decided = _decided(body)
    assert "deadline" in decided  # the record has a future deadline: decided from a stored field of the record
    assert decided <= set(body["unverified_criteria"])


def test_the_verdict_and_the_hard_constraint_outcomes_do_not_change(authed_user, session):
    authed_user["client"].put("/profile", headers=authed_user["headers"], json={"nationality": "Pakistani"})
    verified = _match(authed_user, _record(session, VerificationStatus.VERIFIED).id)
    listed = _match(authed_user, _record(session, VerificationStatus.LISTED).id)

    assert {k: v for k, v in verified.items() if k not in GOLDEN_IGNORED} == {k: v for k, v in listed.items() if k not in GOLDEN_IGNORED}
    assert verified["eligibility_verdict"] == listed["eligibility_verdict"]
    assert verified["hard_constraints"] == listed["hard_constraints"]


def test_list_matches_carries_the_status_of_each_record_and_keeps_the_ranking(authed_user, session):
    authed_user["client"].put("/profile", headers=authed_user["headers"], json={"nationality": "Pakistani"})
    listed = _record(session, VerificationStatus.LISTED)
    verified = _record(session, VerificationStatus.VERIFIED)
    _match(authed_user, listed.id)
    _match(authed_user, verified.id)

    response = authed_user["client"].get("/matches", headers=authed_user["headers"])
    assert response.status_code == 200
    by_id = {item["scholarship_id"]: item for item in response.json()}
    assert by_id[str(listed.id)]["record_status"] == "listed"
    assert by_id[str(verified.id)]["record_status"] == "verified"
    assert "deadline" in by_id[str(listed.id)]["unverified_criteria"]
    assert "deadline" not in by_id[str(verified.id)]["unverified_criteria"]
    # ranking is the unchanged formula: verdict then strength, never the record status
    keys = [(i["eligibility_verdict"], i["match_strength"]) for i in response.json()]
    order = {"eligible": 0, "likely": 1, "possibly": 2, "unknown_requires_verification": 3, "not": 4}
    strength = {"strong": 0, "possible": 1, "not": 2}
    assert keys == sorted(keys, key=lambda k: (order[k[0]], strength[k[1]]))


def test_match_url_reports_the_status_of_the_record_it_stored(authed_user):
    client, headers = authed_user["client"], authed_user["headers"]
    client.put("/profile", headers=headers, json={"nationality": "Pakistani"})
    extracted = ExtractedScholarshipData(
        name="Url Fund", provider="Test University", country="Germany", field="Computer Science", degree_level="MS",
        funding_status="fully_funded", official_application_url="https://example.test/apply", deadline=FUTURE.isoformat(),
        requirements=[ExtractedRequirement(category="gpa", key="min_gpa", value=3.0, mandatory=True, value_status="known", confidence="verified")],
    )
    url = f"https://example.test/{uuid.uuid4().hex}"
    with (
        patch("app.workflows.url_match.graph.fetch_url", return_value=FetchResult(url=url, success=True, status_code=200, html="<html><body>Scholarship details</body></html>")),
        patch("app.workflows.url_match.graph.extract_requirements_from_page", return_value=extracted),
        patch("app.workflows.url_match.graph.ingest_html_page", return_value=0),
    ):
        response = client.post("/scholarships/match-url", headers=headers, json={"url": url})
    assert response.status_code == 200, response.text
    verdict = response.json()["verdict"]
    assert verdict["record_status"] == "unverified"  # a URL match never makes a record verified
    assert "deadline" in verdict["unverified_criteria"]
