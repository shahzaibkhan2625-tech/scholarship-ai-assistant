"""004 T508 (FR-VERIFY-6, contracts/api-delta.md section 2): `GET /scholarships/{id}` after feature 004.

`verification_status` can be `listed`; the new fields are optional with defaults, so a client written against 003 keeps
parsing the response: `deadline_state` `unknown`, `official_page_url` null, `confirmed_at` null, `evidence` `[]`,
`countries` `[]`, `country_groups` `[]`, `country_raw` null. Real (rolled-back) DB."""

import uuid

import pytest

from app.data.repositories import scholarship_repo
from app.models.scholarship import LifecycleStatus, Scholarship, VerificationStatus

OLD_KEYS = {"id", "name", "lifecycle_status", "verification_status", "last_verified_at", "deadline"}


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


def _make(session, status):
    return scholarship_repo.create(
        session,
        Scholarship(
            name=f"View4 {uuid.uuid4().hex[:8]}", official_scholarship_url=f"https://view4.example.test/{uuid.uuid4().hex}",
            lifecycle_status=LifecycleStatus.UNVERIFIED, verification_status=status,
        ),
    )


def _get(user, scholarship_id):
    response = user["client"].get(f"/scholarships/{scholarship_id}", headers=user["headers"])
    assert response.status_code == 200, response.text
    return response.json()


def test_a_listed_record_reads_listed(authed_user, session):
    body = _get(authed_user, _make(session, VerificationStatus.LISTED).id)
    assert body["verification_status"] == "listed"
    assert body["lifecycle_status"] == "unverified"


def test_the_new_fields_are_present_with_their_defaults(authed_user, session):
    body = _get(authed_user, _make(session, VerificationStatus.LISTED).id)
    assert OLD_KEYS <= set(body)
    assert body["deadline_state"] == "unknown"
    assert body["official_page_url"] is None
    assert body["confirmed_at"] is None
    assert body["evidence"] == []
    assert body["countries"] == []
    assert body["country_groups"] == []
    assert body["country_raw"] is None


def test_a_client_that_only_knows_the_003_fields_still_parses_the_response(authed_user, session):
    from pydantic import BaseModel, ConfigDict

    from app.models.scholarship import LifecycleStatus as LS

    class OldClientView(BaseModel):  # the 003 shape: extra fields are ignored, as a tolerant client would
        model_config = ConfigDict(extra="ignore")
        id: uuid.UUID
        name: str
        lifecycle_status: LS
        verification_status: str
        deadline: str | None = None

    for status in VerificationStatus:
        view = OldClientView.model_validate(_get(authed_user, _make(session, status).id))
        assert view.verification_status == status.value


def test_the_route_is_still_read_only_and_authenticated(client, authed_user, session):
    row = _make(session, VerificationStatus.LISTED)
    assert client.get(f"/scholarships/{row.id}").status_code == 401
    assert authed_user["client"].post(f"/scholarships/{row.id}", headers=authed_user["headers"]).status_code in (404, 405, 422)
