"""004 T568 (FR-INDEX-2, audit R-05, SC-007): re-ingesting a page replaces its chunks.

Each ingest writes a fresh `generation` token and `ingested_at` into every payload. The order is embed, upsert all the new
points, then delete the page's points whose generation is not the new one. A failure at the embed or the upsert deletes nothing
(the page keeps its old chunks); a failure at the delete is logged and leaves old and new side by side. A page that shrinks
leaves no stale high-index chunk, and N ingests leave one ingest's worth of points. Only the provider, the gate and Qdrant
are fake."""

import logging
import uuid

import pytest
from qdrant_client.models import PayloadSchemaType

from app.core import llm, llm_gate
from app.core.llm_gate import Priority, llm_priority
from app.data.vectors import qdrant_client
from app.rag.embed import ingest_html_page
from tests.qdrant_fake import FakeEmbedProvider, FakeQdrant


class AllowGate:
    def acquire(self, request_type, priority):
        return None

    def report_provider_error(self, request_type, error):
        return None


@pytest.fixture
def world(monkeypatch):
    qdrant, provider = FakeQdrant(), FakeEmbedProvider()
    monkeypatch.setattr(qdrant_client, "get_qdrant_client", lambda: qdrant)
    monkeypatch.setattr(llm, "get_gemini_client", lambda: provider)
    llm_gate.install_gate(AllowGate())
    yield SimpleNamespaceWorld(qdrant, provider)
    llm_gate.install_gate(None)


class SimpleNamespaceWorld:
    def __init__(self, qdrant, provider):
        self.qdrant, self.provider = qdrant, provider
        self.sid = str(uuid.uuid4())

    def page(self, words: int) -> str:
        return "<html><body><p>" + " ".join(f"w{n}" for n in range(words)) + "</p></body></html>"

    def ingest(self, html, url="https://example.test/page"):
        with llm_priority(Priority.BACKFILL):
            return ingest_html_page(html, source_url=url, scholarship_id=self.sid)


def test_every_payload_carries_a_fresh_generation_and_ingested_at(world):
    world.ingest(world.page(500))
    first = world.qdrant.payloads(scholarship_id=world.sid)
    assert first and all(p["generation"] and p["ingested_at"] for p in first)
    assert len({p["generation"] for p in first}) == 1  # one token per ingest
    world.ingest(world.page(500))
    assert len({p["generation"] for p in world.qdrant.payloads(scholarship_id=world.sid)}) == 1  # the old token is gone
    assert world.qdrant.payloads(scholarship_id=world.sid)[0]["generation"] != first[0]["generation"]


def test_the_order_is_upsert_then_delete(world):
    world.ingest(world.page(300))
    world.qdrant.calls.clear()
    world.ingest(world.page(300))
    assert world.qdrant.calls[-2:] == ["upsert", "delete"]  # and the embedding came before the upsert (it has to: the vectors)


def test_n_ingests_leave_one_ingests_worth_of_points(world):
    world.ingest(world.page(450))
    one = len(world.qdrant.points)
    for _ in range(3):
        world.ingest(world.page(450))
    assert len(world.qdrant.points) == one  # BR-04: 2 ingests used to leave 4 ids


def test_a_page_that_shrinks_leaves_no_stale_high_index_chunk(world):
    world.ingest(world.page(900))
    big = len(world.qdrant.points)
    world.ingest(world.page(150))
    assert 0 < len(world.qdrant.points) < big
    assert all("w899" not in p["text"] for p in world.qdrant.payloads(scholarship_id=world.sid))


def test_pre_004_points_of_the_page_without_a_generation_are_replaced_too(world):
    url = "https://example.test/page"
    world.qdrant.add({"scholarship_id": world.sid, "source_url": url, "text": "old", "retrieved_at": "2026-01-01T00:00:00+00:00"})
    world.ingest(world.page(100), url)
    assert all(p["text"] != "old" for p in world.qdrant.payloads(scholarship_id=world.sid))


def test_other_pages_and_other_records_are_left_alone(world):
    world.qdrant.add({"scholarship_id": world.sid, "source_url": "https://example.test/other", "text": "keep", "generation": "g0"})
    world.qdrant.add({"scholarship_id": "someone-else", "source_url": "https://example.test/page", "text": "keep too", "generation": "g0"})
    world.ingest(world.page(100))
    texts = {p["payload"]["text"] for p in world.qdrant.points.values()}
    assert {"keep", "keep too"} <= texts


def test_an_embedding_failure_deletes_nothing_and_the_page_keeps_its_old_chunks(world):
    world.ingest(world.page(300))
    before = {pid: dict(p["payload"]) for pid, p in world.qdrant.points.items()}
    world.provider.fail = True
    with pytest.raises(Exception):
        world.ingest(world.page(300))
    assert {pid: p["payload"] for pid, p in world.qdrant.points.items()} == before


def test_an_upsert_failure_deletes_nothing(world):
    world.ingest(world.page(300))
    before = {pid: dict(p["payload"]) for pid, p in world.qdrant.points.items()}
    world.qdrant.fail_on.add("upsert")
    with pytest.raises(Exception):
        world.ingest(world.page(300))
    assert {pid: p["payload"] for pid, p in world.qdrant.points.items()} == before


def test_a_delete_failure_is_logged_and_leaves_old_and_new_side_by_side(world, caplog):
    world.ingest(world.page(300))
    old = len(world.qdrant.points)
    world.qdrant.fail_on.add("delete")
    with caplog.at_level(logging.WARNING):
        stored = world.ingest(world.page(300))  # the ingest itself succeeds
    assert stored > 0 and len(world.qdrant.points) == old + stored
    assert any("RuntimeError" in r.getMessage() for r in caplog.records)  # the exception TYPE is logged, never page text
    assert len({p["generation"] for p in world.qdrant.payloads(scholarship_id=world.sid)}) == 2
    world.qdrant.fail_on.clear()
    world.ingest(world.page(300))  # repaired by the next ingest
    assert len({p["generation"] for p in world.qdrant.payloads(scholarship_id=world.sid)}) == 1


def test_ensure_collection_adds_keyword_indexes_for_source_url_and_generation(world):
    world.qdrant.exists = True
    world.qdrant.schema = {"scholarship_id": PayloadSchemaType.KEYWORD}  # a collection from before 004: self-heal
    qdrant_client.ensure_collection()
    assert {"scholarship_id", "source_url", "generation"} <= set(world.qdrant.schema)
    assert world.qdrant.schema["source_url"] == PayloadSchemaType.KEYWORD == world.qdrant.schema["generation"]
    world.qdrant.calls.clear()
    qdrant_client.ensure_collection()
    assert world.qdrant.calls == []  # idempotent
