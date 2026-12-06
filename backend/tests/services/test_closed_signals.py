"""004 T552 (FR-DATA-3, OQ-5, audit SM-01): the two explicit signals that close a record, and the one that must stay off.

(a) A `closing_evidence` sentence from the confirmation extraction that is re-found in the fetched page sets
`closing_status=closed` and the record's lifecycle follows the existing rule (`compute_lifecycle_status`: closing_status
`closed` gives `closed`); an ungrounded one changes nothing. (b) The D2 absence gate is unchanged and nothing in 004 sets
`listing_complete` for any source: a test reads `seed_sources.yaml` and the code. Started at the scheduler step
`drain_record_confirmation` (fake network, provider, gate and Qdrant)."""

import json
import re
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models.scholarship import LifecycleStatus, ScholarshipField, VerificationStatus
from app.services import record_confirmation as rc
from tests.services.confirmation_world import NOW, World, close_world

CLOSED_SENTENCE = "Applications for this scholarship are now closed."
BACKEND = Path(__file__).resolve().parents[2]


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()
    close_world()


def _drain(world):
    return rc.drain_record_confirmation(world.session, now=NOW, fetch=world.fetch, sleep=world.sleep)


def _with_closing(world, record, sentence):
    reply = world.standard_reply(record)
    reply["closing_evidence"] = sentence
    world.reply_overrides[record.name] = json.dumps(reply)


def test_a_grounded_closing_sentence_closes_the_record(session, monkeypatch):
    world = World(session, monkeypatch, page_extra=f"<p>{CLOSED_SENTENCE}</p>")
    world.rebuild_pages()
    [record] = world.records
    _with_closing(world, record, CLOSED_SENTENCE)
    _drain(world)
    refreshed = world.refresh(record)
    assert refreshed.closing_status == "closed" and refreshed.lifecycle_status == LifecycleStatus.CLOSED
    row = session.execute(
        select(ScholarshipField).where(ScholarshipField.scholarship_id == record.id, ScholarshipField.key == "closing_evidence")
    ).scalar_one()
    assert row.evidence_snippet == CLOSED_SENTENCE  # the verbatim sentence is kept as the evidence


def test_a_closed_record_that_was_confirmed_stays_closed_not_verified_lifecycle(session, monkeypatch):
    world = World(session, monkeypatch, page_extra=f"<p>{CLOSED_SENTENCE}</p>")
    world.rebuild_pages()
    [record] = world.records
    _with_closing(world, record, CLOSED_SENTENCE)
    _drain(world)
    refreshed = world.refresh(record)
    # confirmed on its own page (status), but the lifecycle says it is closed: promotion does not reopen it
    assert refreshed.verification_status == VerificationStatus.VERIFIED and refreshed.lifecycle_status == LifecycleStatus.CLOSED


def test_an_ungrounded_closing_sentence_does_nothing(session, monkeypatch):
    world = World(session, monkeypatch)  # the page does not say it is closed
    [record] = world.records
    _with_closing(world, record, CLOSED_SENTENCE)
    _drain(world)
    refreshed = world.refresh(record)
    assert refreshed.closing_status is None and refreshed.lifecycle_status != LifecycleStatus.CLOSED
    assert session.execute(
        select(ScholarshipField).where(ScholarshipField.scholarship_id == record.id, ScholarshipField.key == "closing_evidence")
    ).first() is None


def test_a_failed_fetch_never_closes_a_record(session, monkeypatch):
    world = World(session, monkeypatch, page_extra=f"<p>{CLOSED_SENTENCE}</p>")
    world.rebuild_pages()
    [record] = world.records
    _with_closing(world, record, CLOSED_SENTENCE)
    world.fetch_failures.add(world.page_url(record))
    _drain(world)
    refreshed = world.refresh(record)
    assert refreshed.closing_status is None and refreshed.lifecycle_status != LifecycleStatus.CLOSED


def test_no_seed_source_sets_listing_complete():
    seeds = (BACKEND / "app" / "data" / "seeds" / "seed_sources.yaml").read_text(encoding="utf-8")
    assert "listing_complete" not in seeds  # OQ-5: an operator decision, recommended not in 004


def test_no_code_sets_listing_complete():
    """The only use of the flag in `backend/app` is the D2 gate that READS it: one `.get("listing_complete")` call."""
    import ast

    uses = []
    for path in sorted((BACKEND / "app").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and node.value == "listing_complete":
                parent = parents[id(node)]
                is_docstring = isinstance(parent, ast.Expr)
                if not is_docstring:
                    uses.append((path.relative_to(BACKEND).as_posix(), type(parent).__name__, getattr(parent.func, "attr", None) if isinstance(parent, ast.Call) else None))
    assert uses == [("app/workflows/source_monitor/graph.py", "Call", "get")]
