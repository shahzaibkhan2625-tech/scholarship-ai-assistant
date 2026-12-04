"""004 T504 (FR-VERIFY-6, SC-004): Q&A never labels a fact Verified when the record is not `verified`.

Starts at `POST /scholarships/{id}/qa`. Only retrieval (Qdrant) and the LLM provider are faked, exactly like
`tests/api/test_qa_api.py`. A `verified` record keeps today's labels; any other status caps the label at `inferred`;
nothing grounded still answers `unknown`. Real (rolled-back) DB."""

import uuid
from unittest.mock import patch

import pytest

from app.data.repositories import scholarship_repo
from app.models.scholarship import LifecycleStatus, Scholarship, VerificationStatus
from app.rag.retrieve import RetrievedChunk

CHUNK = RetrievedChunk(
    text="This scholarship does not require the GRE. IELTS 6.5 is mandatory.",
    source_url="https://example.test/official-page",
    score=0.9,
    retrieved_at="2026-01-01T00:00:00+00:00",
)
ANSWER = "This scholarship does not require the GRE."


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


def _record(session, status: VerificationStatus) -> Scholarship:
    return scholarship_repo.create(
        session,
        Scholarship(
            name=f"Qa4 {uuid.uuid4().hex[:8]}", official_scholarship_url=f"https://qa4.example.test/{uuid.uuid4().hex}",
            verification_status=status, lifecycle_status=LifecycleStatus.UNVERIFIED,
        ),
    )


def _ask(user, scholarship_id, chunks=(CHUNK,), answer=ANSWER):
    with (
        patch("app.agents.research_qa.agent.retrieve", return_value=list(chunks)),
        patch("app.core.llm.generate_text", return_value=answer),
    ):
        response = user["client"].post(
            f"/scholarships/{scholarship_id}/qa", headers=user["headers"], json={"question": "Does this require GRE?"}
        )
    assert response.status_code == 200, response.text
    return response.json()


def test_a_verified_record_keeps_todays_labels(authed_user, session):
    body = _ask(authed_user, _record(session, VerificationStatus.VERIFIED).id)
    assert body["confidence"] == "verified"
    assert body["record_status"] == "verified"
    assert body["evidence_snippet"]


@pytest.mark.parametrize(
    "status", [VerificationStatus.LISTED, VerificationStatus.UNVERIFIED, VerificationStatus.CONFLICTING]
)
def test_any_other_status_caps_the_label_at_inferred_even_when_fully_grounded(authed_user, session, status):
    body = _ask(authed_user, _record(session, status).id)
    assert body["confidence"] == "inferred"  # the answer is fully grounded in the chunk, and still never Verified
    assert body["record_status"] == status.value
    assert body["source_url"] == "https://example.test/official-page"


def test_nothing_grounded_is_still_unknown_for_a_listed_record(authed_user, session):
    body = _ask(authed_user, _record(session, VerificationStatus.LISTED).id, chunks=())
    assert body["confidence"] == "unknown"
    assert body["record_status"] == "listed"
    assert body["source_url"] is None


def test_an_unrelated_answer_is_unknown_for_a_listed_record(authed_user, session):
    body = _ask(authed_user, _record(session, VerificationStatus.LISTED).id, answer="Tuition is paid in euros and is refunded.")
    assert body["confidence"] == "unknown"


def test_a_record_the_database_does_not_hold_keeps_todays_behaviour(authed_user):
    body = _ask(authed_user, uuid.uuid4())
    assert body["confidence"] == "verified"  # no record, so nothing to cap by: unchanged from before 004
    assert body["record_status"] is None
