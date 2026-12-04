"""004 T537 (FR-VERIFY-9, FR-VERIFY-1, contracts/api-delta.md section 2): evidence and deadline state on the read side.

After a confirmation pass, `GET /scholarships/{id}` returns `deadline_state`, `official_page_url`, `confirmed_at` and
`evidence` entries whose snippets are at most 300 characters and are verbatim quotes of the page; scalar facts keep their
snippet in `scholarship_fields.evidence_snippet`, requirements and funding in their own `evidence_snippet` columns; Q&A for
a promoted record carries `evidence_snippet` and `record_status`. Only the network, the provider client, the gate and
Qdrant are fake."""

import json
from unittest.mock import patch

import pytest

from app.rag.loaders import load_html
from app.rag.retrieve import RetrievedChunk
from app.services import record_confirmation as rc
from tests.services.confirmation_world import DEADLINE_SENTENCE, GPA_QUOTE, NOW, World, close_world

FUNDING_SENTENCE = "The scholarship covers tuition fees in full and a monthly stipend."


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()
    close_world()


def _drain(world):
    return rc.drain_record_confirmation(world.session, now=NOW, fetch=world.fetch, sleep=world.sleep)


def _get(user, record):
    response = user["client"].get(f"/scholarships/{record.id}", headers=user["headers"])
    assert response.status_code == 200, response.text
    return response.json()


def _facts(body):
    return {entry["fact"]: entry for entry in body["evidence"]}


def test_a_promoted_record_returns_its_state_page_and_verbatim_evidence(session, monkeypatch, authed_user):
    world = World(session, monkeypatch, page_extra=f"<p>{FUNDING_SENTENCE}</p>")
    world.rebuild_pages()
    [record] = world.records
    reply = world.standard_reply(record)
    reply["funding_details"] = {"tuition_coverage": "full", "stipend": "monthly", "evidence": FUNDING_SENTENCE}
    world.reply_overrides[record.name] = json.dumps(reply)
    _drain(world)

    body = _get(authed_user, record)
    assert body["verification_status"] == "verified" and body["lifecycle_status"] == "verified"
    assert body["deadline_state"] == "date" and body["deadline"] == "2027-01-15"
    assert body["official_page_url"] == world.page_url(record)
    assert body["confirmed_at"] is not None
    facts = _facts(body)
    assert facts["deadline"]["snippet"] == DEADLINE_SENTENCE and facts["deadline"]["value_status"] == "known"
    assert facts["requirement:min_gpa"]["snippet"] == GPA_QUOTE
    assert facts["funding"]["snippet"] == FUNDING_SENTENCE
    page_text = load_html(world.pages[world.page_url(record)], source_url="", scholarship_id="").text.lower()
    for entry in body["evidence"]:
        assert len(entry["snippet"]) <= 300
        assert entry["source_url"] == world.page_url(record)
        assert " ".join(entry["snippet"].lower().split()) in page_text  # a verbatim quote of the page


def test_the_snippets_are_also_stored_on_the_rows_they_support(session, monkeypatch):
    world = World(session, monkeypatch)
    [record] = world.records
    _drain(world)
    refreshed = world.refresh(record)
    assert next(f for f in refreshed.fields if f.key == "deadline").evidence_snippet == DEADLINE_SENTENCE
    assert [r.evidence_snippet for r in refreshed.requirements] == [GPA_QUOTE]


def test_a_snippet_longer_than_300_characters_is_trimmed(session, monkeypatch, authed_user):
    long_sentence = "Applicants must satisfy every one of the following academic conditions " + "in full and in writing " * 20 + "before applying."
    world = World(session, monkeypatch, page_extra=f"<p>{long_sentence}</p>")
    world.rebuild_pages()
    [record] = world.records
    reply = world.standard_reply(record)
    reply["requirements"].append(
        {"category": "academic", "key": "conditions", "value": None, "mandatory": True, "evidence": long_sentence}
    )
    world.reply_overrides[record.name] = json.dumps(reply)
    _drain(world)
    snippet = _facts(_get(authed_user, record))["requirement:conditions"]["snippet"]
    assert len(snippet) <= 300 and snippet.endswith("...")
    assert long_sentence.startswith(snippet[:-3])


def test_a_record_that_did_not_qualify_shows_its_page_and_the_facts_that_did_ground(session, monkeypatch, authed_user):
    world = World(session, monkeypatch)
    [record] = world.records
    reply = world.standard_reply(record)
    reply.update(deadline=None, deadline_kind=None, deadline_evidence=None)
    world.reply_overrides[record.name] = json.dumps(reply)
    _drain(world)
    body = _get(authed_user, record)
    assert body["verification_status"] == "listed"
    assert body["deadline_state"] == "unknown" and body["deadline"] is None
    assert body["official_page_url"] == world.page_url(record)  # found and fetched, not promoted
    assert body["confirmed_at"] is None
    assert list(_facts(body)) == ["requirement:min_gpa"]


def test_a_rolling_deadline_is_returned_as_its_own_state(session, monkeypatch, authed_user):
    sentence = "Applications are accepted all year round."
    world = World(session, monkeypatch, page_extra=f"<p>{sentence}</p>")
    world.rebuild_pages()
    [record] = world.records
    reply = world.standard_reply(record)
    reply.update(deadline=None, deadline_kind="rolling", deadline_evidence=sentence)
    world.reply_overrides[record.name] = json.dumps(reply)
    _drain(world)
    body = _get(authed_user, record)
    assert body["deadline_state"] == "rolling" and body["deadline"] is None
    assert body["verification_status"] == "verified"  # a grounded non-date state qualifies (ADR-0013)
    assert _facts(body)["deadline_state"]["snippet"] == sentence


def test_a_record_nobody_has_looked_at_returns_the_defaults(session, monkeypatch, authed_user):
    world = World(session, monkeypatch)
    [record] = world.records
    body = _get(authed_user, record)
    assert body["deadline_state"] == "unknown" and body["official_page_url"] is None and body["confirmed_at"] is None
    assert body["evidence"] == []


def test_qa_for_a_promoted_record_carries_the_evidence_snippet_and_the_record_status(session, monkeypatch, authed_user):
    world = World(session, monkeypatch)
    [record] = world.records
    _drain(world)
    chunk = RetrievedChunk(
        text="Applicants must hold a Bachelor degree with a minimum GPA of 3.5.", source_url=world.page_url(record), score=0.9,
        retrieved_at="2026-12-05T00:00:00+00:00",
    )
    with (
        patch("app.agents.research_qa.agent.retrieve", return_value=[chunk]),
        patch("app.core.llm.generate_text", return_value="Applicants must hold a Bachelor degree with a minimum GPA of 3.5."),
    ):
        response = authed_user["client"].post(
            f"/scholarships/{record.id}/qa", headers=authed_user["headers"], json={"question": "What GPA is needed?"}
        )
    body = response.json()
    assert response.status_code == 200
    assert body["confidence"] == "verified" and body["record_status"] == "verified"
    assert body["evidence_snippet"] and body["source_url"] == world.page_url(record)
