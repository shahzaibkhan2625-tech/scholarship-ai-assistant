"""004 T506 (FR-VERIFY-6, audit RD-02): readiness never trusts a requirement of a record that is not `verified`.

Starts at `POST /applications/{id}/plan`. A requirement stored with `confidence=verified` (which the extraction model
labelled itself, audit T-07) must read `needs_official_verification` when its record is not `verified`; for a
`verified` record the decision table is unchanged. Real (rolled-back) DB; nothing is faked."""

import uuid

import pytest

from app.models.application import Application, ReadinessLabel
from app.models.requirement import Requirement, RequirementCategory
from app.models.scholarship import LifecycleStatus, Scholarship, VerificationStatus


@pytest.fixture
def make_application(db_session_factory):
    def _make(user_id, status: VerificationStatus, *, value_status="known", confidence="verified") -> uuid.UUID:
        session = db_session_factory()
        try:
            scholarship = Scholarship(
                name=f"Ready4 {uuid.uuid4().hex[:8]}", official_scholarship_url=f"https://ready4.example.test/{uuid.uuid4().hex}",
                verification_status=status, lifecycle_status=LifecycleStatus.UNVERIFIED,
            )
            session.add(scholarship)
            session.flush()
            session.add(
                Requirement(
                    scholarship_id=scholarship.id, category=RequirementCategory.ACADEMIC, key="transcript", mandatory=True,
                    value_status=value_status, confidence=confidence,
                )
            )
            application = Application(user_id=user_id, scholarship_id=scholarship.id)
            session.add(application)
            session.commit()
            return application.id
        finally:
            session.close()

    return _make


def _labels(user, application_id) -> list[str]:
    response = user["client"].post(f"/applications/{application_id}/plan", headers=user["headers"])
    assert response.status_code == 200, response.text
    return [item["readiness_label"] for item in response.json()["checklist"]]


def test_a_verified_record_keeps_the_existing_decision_table(authed_user, make_application):
    labels = _labels(authed_user, make_application(authed_user["user_id"], VerificationStatus.VERIFIED))
    assert labels and ReadinessLabel.NEEDS_OFFICIAL_VERIFICATION.value not in labels


@pytest.mark.parametrize(
    "status", [VerificationStatus.LISTED, VerificationStatus.UNVERIFIED, VerificationStatus.CONFLICTING]
)
def test_a_record_that_is_not_verified_reads_needs_official_verification(authed_user, make_application, status):
    labels = _labels(authed_user, make_application(authed_user["user_id"], status))
    assert labels == [ReadinessLabel.NEEDS_OFFICIAL_VERIFICATION.value]


def test_a_not_applicable_requirement_is_still_human_review_for_a_listed_record(authed_user, make_application):
    application_id = make_application(
        authed_user["user_id"], VerificationStatus.LISTED, value_status="not_applicable", confidence="verified"
    )
    assert _labels(authed_user, application_id) == [ReadinessLabel.NEEDS_HUMAN_REVIEW.value]  # first rule of the table
