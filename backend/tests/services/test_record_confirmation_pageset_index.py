"""006 T650 (FR-PAGES-7, SC-001): every fetched page of a set is indexed by the existing replace-by-generation rule, and
Q&A can answer from a sibling page. Real (rolled-back) database; fake network, provider, gate and Qdrant."""

from unittest.mock import patch

import pytest

from app.models.scholarship import VerificationStatus
from app.rag.retrieve import RetrievedChunk
from app.services import record_confirmation as rc
from tests.services.confirmation_world import ELIGIBILITY_SENTENCE, NOW, close_world
from tests.services.pageset_world import APPLY_FILE, ELIGIBILITY_FILE, PageSetWorld

PAYLOAD_KEYS = {
    "scholarship_id", "source_url", "text", "retrieved_at", "ingested_at", "generation", "section_type", "degree_level", "country",
}


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()
    close_world()


def _drain(world):
    return rc.drain_record_confirmation(world.session, now=NOW, fetch=world.fetch, sleep=world.sleep)


def _urls(world, record):
    return [world.page_url(record), world.sibling_url(record, ELIGIBILITY_FILE), world.sibling_url(record, APPLY_FILE)]


def test_every_fetched_page_is_indexed_new_points_before_old_ones_are_deleted(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch)
    [record] = world.records
    events = []
    monkeypatch.setattr(
        "app.rag.embed.upsert_chunks", lambda payloads, vectors, *a, **kw: events.append(("upsert", payloads[0]["source_url"], payloads))
    )
    monkeypatch.setattr(
        "app.rag.embed.delete_other_generations", lambda sid, url, generation: events.append(("delete", url, generation))
    )
    _drain(world)
    assert [(e[0], e[1]) for e in events] == [(op, url) for url in _urls(world, record) for op in ("upsert", "delete")]
    for kind, _, payloads in events:
        if kind == "upsert":
            assert all(set(p) == PAYLOAD_KEYS and p["scholarship_id"] == str(record.id) for p in payloads)


def test_a_page_that_was_not_fetched_is_not_indexed(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch)
    [record] = world.records
    world.fetch_failures.add(world.sibling_url(record, APPLY_FILE))
    _drain(world)
    assert [p[0]["source_url"] for p, _ in world.upserts] == _urls(world, record)[:2]


def test_the_intro_page_is_the_records_official_url_and_only_on_promotion(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch)
    [record] = world.records
    world.fetch_failures.add(world.sibling_url(record, APPLY_FILE))
    _drain(world)
    assert world.refresh(record).official_scholarship_url == f"https://www.{world.host}"
    world.fetch_failures.clear()
    rc.drain_record_confirmation(session, now=NOW.replace(day=20), fetch=world.fetch, sleep=world.sleep)
    r = world.refresh(record)
    assert r.verification_status == VerificationStatus.VERIFIED and r.official_scholarship_url == world.page_url(record)


def test_qa_answers_from_a_sibling_pages_chunk(session, monkeypatch, authed_user):
    world = PageSetWorld(session, monkeypatch)
    [record] = world.records
    _drain(world)
    sibling = world.sibling_url(record, ELIGIBILITY_FILE)
    [payload] = [p for batch, _ in world.upserts for p in batch if p["source_url"] == sibling]
    chunk = RetrievedChunk(text=ELIGIBILITY_SENTENCE, source_url=payload["source_url"], score=0.9, retrieved_at=payload["retrieved_at"])
    with (
        patch("app.agents.research_qa.agent.retrieve", return_value=[chunk]),
        patch("app.core.llm.generate_text", return_value=ELIGIBILITY_SENTENCE),
    ):
        response = authed_user["client"].post(
            f"/scholarships/{record.id}/qa", headers=authed_user["headers"], json={"question": "What GPA is needed?"}
        )
    assert response.status_code == 200
    body = response.json()
    assert body["source_url"] == sibling and body["record_status"] == "verified"
