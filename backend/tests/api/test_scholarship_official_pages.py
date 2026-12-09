"""006 T653 (FR-PAGES-4, FR-PAGES-7): `GET /scholarships/{id}` shows the record's page set and each fact's page.

Additive only: a record without a set answers as before. Only the network, the provider client, the gate and Qdrant are
fake."""

import uuid

import pytest

from app.data.repositories import scholarship_repo
from app.models.requirement import Requirement, RequirementCategory
from app.models.scholarship import LifecycleStatus, Scholarship, VerificationStatus
from app.services import record_confirmation as rc
from tests.services.confirmation_world import NOW, close_world
from tests.services.pageset_world import APPLY_FILE, ELIGIBILITY_FILE, PageSetWorld


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()
    close_world()


def _get(user, scholarship_id):
    response = user["client"].get(f"/scholarships/{scholarship_id}", headers=user["headers"])
    assert response.status_code == 200, response.text
    return response.json()


def test_a_record_with_a_set_lists_its_pages_in_order(session, monkeypatch, authed_user):
    world = PageSetWorld(session, monkeypatch)
    [record] = world.records
    world.fetch_failures.add(world.sibling_url(record, APPLY_FILE))
    rc.drain_record_confirmation(session, now=NOW, fetch=world.fetch, sleep=world.sleep)
    pages = _get(authed_user, record.id)["official_pages"]
    assert [(p["url"], p["role"], p["outcome"]) for p in pages] == [
        (world.page_url(record), "intro", "fetched"),
        (world.sibling_url(record, ELIGIBILITY_FILE), "eligibility", "fetched"),
        (world.sibling_url(record, APPLY_FILE), "apply", "fetch_failed"),
    ]
    assert all(set(p) == {"url", "role", "fetched_at", "outcome"} for p in pages)
    assert pages[0]["fetched_at"].startswith("2026-12-05") and pages[2]["fetched_at"] is None


def test_each_evidence_item_names_the_page_of_its_quote(session, monkeypatch, authed_user):
    world = PageSetWorld(session, monkeypatch)
    [record] = world.records
    rc.drain_record_confirmation(session, now=NOW, fetch=world.fetch, sleep=world.sleep)
    facts = {e["fact"]: e for e in _get(authed_user, record.id)["evidence"]}
    assert facts["requirement:min_gpa"]["evidence_url"] == world.sibling_url(record, ELIGIBILITY_FILE)
    assert facts["deadline"]["evidence_url"] == world.sibling_url(record, APPLY_FILE)
    assert facts["deadline"]["source_url"] == world.page_url(record)  # unchanged: the record's own page


def test_a_record_from_before_006_answers_as_before(session, authed_user):
    record = scholarship_repo.create(
        session,
        Scholarship(
            name=f"Old {uuid.uuid4().hex[:8]}", official_scholarship_url="https://old.example.test",
            lifecycle_status=LifecycleStatus.UNVERIFIED, verification_status=VerificationStatus.LISTED,
        ),
    )
    session.add(Requirement(
        scholarship_id=record.id, key="k", category=RequirementCategory.ACADEMIC, value="x", value_status="known",
        confidence="verified", evidence_snippet="a quote",
    ))
    session.commit()
    body = _get(authed_user, record.id)
    assert body["official_pages"] == []
    [entry] = body["evidence"]
    assert entry["evidence_url"] is None and entry["snippet"] == "a quote" and entry["source_url"] is None
