"""004 T570 (FR-INDEX-1, SC-006, research R-12): the confirmation step splits the chunk list into batches of at most
`EMBED_BATCH_MAX` texts and counts each call under the `backfill` class and the request type `embed`.

Started at the scheduler step `drain_record_confirmation` with the recording gate of the confirmation world, a fake provider
client and a fake Qdrant. A short page is one embedding request."""

import pytest

from app.core.config import settings
from app.core.llm_gate import Priority, RequestType
from app.data.vectors import qdrant_client
from app.services import record_confirmation as rc
from tests.qdrant_fake import FakeQdrant
from tests.services.confirmation_world import NOW, World, close_world


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()
    close_world()


def _long_page_world(session, monkeypatch, words):
    extra = "<p>" + " ".join(f"w{n}" for n in range(words)) + "</p>"
    world = World(session, monkeypatch, page_extra=extra)
    world.rebuild_pages()
    qdrant = FakeQdrant()
    monkeypatch.setattr(qdrant_client, "get_qdrant_client", lambda: qdrant)
    monkeypatch.setattr("app.rag.embed.upsert_chunks", qdrant_client.upsert_chunks)  # the real upsert, into the fake store
    return world, qdrant


def _embeds(world):
    return [(t.value, p.value) for t, p in world.gate.seen if t == RequestType.EMBED]


def test_a_long_page_is_embedded_in_batches_of_at_most_the_configured_size(session, monkeypatch):
    monkeypatch.setattr(settings, "embed_batch_max", 3)
    world, qdrant = _long_page_world(session, monkeypatch, 1000)  # about seven chunks
    rc.drain_record_confirmation(session, now=NOW, fetch=world.fetch, sleep=world.sleep)
    [record] = world.records
    stored = len(qdrant.payloads(scholarship_id=str(record.id)))
    assert stored > 3
    assert _embeds(world) == [("embed", "backfill")] * -(-stored // 3)  # ceil(stored / 3) calls, every one in the backfill class
    assert Priority.USER_FACING not in {p for _, p in world.gate.seen}


def test_a_short_page_is_one_embedding_request(session, monkeypatch):
    world, qdrant = _long_page_world(session, monkeypatch, 40)
    rc.drain_record_confirmation(session, now=NOW, fetch=world.fetch, sleep=world.sleep)
    assert _embeds(world) == [("embed", "backfill")]
    assert world.generate_count() == 1  # and the one extraction, unchanged


def test_the_default_batch_size_is_the_documented_setting():
    from app.core.config import Settings

    assert Settings.model_fields["embed_batch_max"].default == 100


def test_the_limit_is_never_exceeded_whatever_the_page_size(session, monkeypatch):
    monkeypatch.setattr(settings, "embed_batch_max", 2)
    world, qdrant = _long_page_world(session, monkeypatch, 700)
    sizes = []
    real = world.client.embed_content

    def spy(*, model, contents, config=None):
        sizes.append(len(contents))
        return real(model=model, contents=contents, config=config)

    world.client.embed_content = spy
    rc.drain_record_confirmation(session, now=NOW, fetch=world.fetch, sleep=world.sleep)
    assert sizes and max(sizes) <= 2 and sum(sizes) == len(qdrant.points)
