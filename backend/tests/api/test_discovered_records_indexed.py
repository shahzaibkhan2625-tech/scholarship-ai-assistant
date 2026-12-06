"""004 T571 (FR-INDEX-1, deviation D-2, SC-009): a discovered record is indexed from its OWN page, and Q&A can use it.

Started at the scheduler step `drain_record_confirmation` (and the operator CLI `record_confirmation run`) with a fake gate,
provider, fetch and Qdrant, then at `POST /scholarships/{id}/qa`. A record whose own page was found and fetched is indexed from
that page (not the listing, not the homepage); a record whose page is never found has no points and Q&A answers Unknown."""

import pytest

from app.data.vectors import qdrant_client
from app.models.scholarship import VerificationStatus
from app.services import record_confirmation as rc
from tests.qdrant_fake import FakeQdrant
from tests.services.confirmation_world import ELIGIBILITY_SENTENCE, NOW, World, close_world

ANSWER = "Applicants must hold a Bachelor degree with a minimum GPA of 3.5."


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()
    close_world()


@pytest.fixture(autouse=True)
def shared_sessions(db_session_factory, monkeypatch):
    import app.data.repositories.db as db_mod

    monkeypatch.setattr(db_mod, "SessionLocal", db_session_factory)


def _world(session, monkeypatch, **kw):
    world = World(session, monkeypatch, **kw)
    qdrant = FakeQdrant()
    monkeypatch.setattr(qdrant_client, "get_qdrant_client", lambda: qdrant)
    monkeypatch.setattr("app.rag.embed.upsert_chunks", qdrant_client.upsert_chunks)
    return world, qdrant


def _ask(user, record, monkeypatch):
    seen = []

    def fake_generate(prompt, *, system_instruction=None, **kwargs):
        seen.append(prompt)
        return ANSWER

    monkeypatch.setattr("app.core.llm.generate_text", fake_generate)
    response = user["client"].post(f"/scholarships/{record.id}/qa", headers=user["headers"], json={"question": "What GPA is needed?"})
    assert response.status_code == 200, response.text
    return response.json(), seen


def test_a_record_with_a_found_page_is_indexed_from_that_page_and_qa_answers_from_it(session, monkeypatch, authed_user):
    world, qdrant = _world(session, monkeypatch)
    [record] = world.records
    rc.drain_record_confirmation(session, now=NOW, fetch=world.fetch, sleep=world.sleep)
    points = qdrant.payloads(scholarship_id=str(record.id))
    assert points and {p["source_url"] for p in points} == {world.page_url(record)}  # not the listing, not the homepage
    assert all(p["generation"] for p in points)
    body, prompts = _ask(authed_user, record, monkeypatch)
    assert prompts and "minimum GPA of 3.5" in prompts[0]  # the answer was grounded in the chunks of its own page
    assert body["answer_text"] == ANSWER and body["confidence"] != "unknown"
    assert body["source_url"] == world.page_url(record)


def test_a_record_whose_page_is_never_found_has_no_points_and_qa_answers_unknown(session, monkeypatch, authed_user):
    world, qdrant = _world(session, monkeypatch, listing_extra="")
    [record] = world.records
    world.pages[world.listing_url] = "<html><body><ul></ul></body></html>"  # the listing no longer names it
    rc.drain_record_confirmation(session, now=NOW, fetch=world.fetch, sleep=world.sleep)
    assert qdrant.points == {} and world.client.embed_calls == 0
    assert world.refresh(record).verification_status == VerificationStatus.LISTED
    body, prompts = _ask(authed_user, record, monkeypatch)
    assert prompts == [] and body["confidence"] == "unknown"  # no chunks: no model call, an honest Unknown


def test_the_operator_cli_run_indexes_the_same_way(session, monkeypatch, authed_user, capsys):
    world, qdrant = _world(session, monkeypatch)
    [record] = world.records
    monkeypatch.setattr(rc, "fetch_url", world.fetch)
    monkeypatch.setattr(rc, "_sleep", world.sleep)
    monkeypatch.setattr(rc, "_install_gate", lambda: None)  # the tests keep their recording gate
    assert rc.main(["run"]) == 0
    points = qdrant.payloads(scholarship_id=str(record.id))
    assert points and {p["source_url"] for p in points} == {world.page_url(record)}
    assert ELIGIBILITY_SENTENCE.split(":")[0] in " ".join(p["text"] for p in points)
    body, _ = _ask(authed_user, record, monkeypatch)
    assert body["confidence"] != "unknown"


def test_a_record_with_a_page_is_indexed_with_its_metadata(session, monkeypatch):
    world, qdrant = _world(session, monkeypatch, page_extra="<p>The scholarship is held in Germany.</p>")
    world.rebuild_pages()
    [record] = world.records
    import json

    reply = world.standard_reply(record)
    reply["country"] = "Germany"
    reply["degree_level"] = "MS"
    world.reply_overrides[record.name] = json.dumps(reply)
    rc.drain_record_confirmation(session, now=NOW, fetch=world.fetch, sleep=world.sleep)
    points = qdrant.payloads(scholarship_id=str(record.id))
    assert points and all(p["country"] == "DE" for p in points)  # the code stored by this very pass (grounded on the page)
    assert all("section_type" in p and p.get("degree_level") is None for p in points)  # the record has no degree level: absent, unknown
