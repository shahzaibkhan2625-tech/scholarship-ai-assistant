"""004 T572 (FR-INDEX-4, research R-14, SC-007, SC-008): the `reindex_chunks` operator command.

Started at `reindex_chunks.main([...])` with a fake Qdrant that holds pre-004 points: random ids, no `generation`, and the
chunks of one page twice (two ingests). DRY-RUN IS THE DEFAULT: it prints counts only and changes nothing. `--apply` keeps the
newest `retrieved_at` points of each (scholarship, page), deletes the older ones, then adds `degree_level`, `country`,
`section_type` and a fresh `generation` with `set_payload`. It makes 0 embedding and 0 generation requests (a gate that fails
the test on any request is installed). A second run changes nothing."""

import uuid

import pytest

from app.core import llm_gate
from app.data.vectors import qdrant_client
from app.models.scholarship import DegreeLevel, Scholarship
from app.services import reindex_chunks as rx
from tests.qdrant_fake import FakeQdrant

OLD, NEW = "2026-10-01T00:00:00+00:00", "2026-11-01T00:00:00+00:00"
TEXTS = ["Eligibility: a Bachelor degree is required.", "The award covers tuition and a stipend.", "Contact us by post."]


class NoRequestGate:
    def __init__(self):
        self.seen = []

    def acquire(self, request_type, priority):
        self.seen.append((request_type, priority))
        raise AssertionError("reindex_chunks must make no provider request")

    def report_provider_error(self, request_type, error):
        return None


@pytest.fixture
def world(db_session_factory, monkeypatch):
    import app.data.repositories.db as db_mod

    monkeypatch.setattr(db_mod, "SessionLocal", db_session_factory)
    session = db_session_factory()
    record = Scholarship(name=f"Reindex {uuid.uuid4().hex[:6]}", official_scholarship_url="https://r.example.test/x", country="FR", degree_level=DegreeLevel.PHD)
    session.add(record)
    session.commit()
    qdrant = FakeQdrant()
    monkeypatch.setattr(qdrant_client, "get_qdrant_client", lambda: qdrant)
    gate = NoRequestGate()
    llm_gate.install_gate(gate)
    url = "https://r.example.test/page"
    for stamp in (OLD, NEW):  # two ingests of one page: six points, three of them stale
        for text in TEXTS:
            qdrant.add({"scholarship_id": str(record.id), "source_url": url, "text": text, "retrieved_at": stamp})
    other = qdrant.add({"scholarship_id": str(uuid.uuid4()), "source_url": "https://gone.example.test/", "text": "orphan", "retrieved_at": NEW})
    yield type("W", (), {"qdrant": qdrant, "gate": gate, "record": record, "url": url, "orphan": other, "session": session})
    llm_gate.install_gate(None)
    session.close()


def _snapshot(qdrant):
    return {pid: dict(p["payload"]) for pid, p in qdrant.points.items()}


def test_dry_run_is_the_default_prints_counts_only_and_changes_nothing(world, capsys):
    before = _snapshot(world.qdrant)
    assert rx.main([]) == 0
    out = capsys.readouterr().out
    assert "dry-run" in out and "nothing written" in out
    assert "points: 7" in out and "pages: 2" in out and "older points to delete: 3" in out and "without generation: 7" in out
    assert "orphan points: 1" in out
    assert _snapshot(world.qdrant) == before and world.qdrant.calls == []
    assert world.record.name not in out and "http" not in out and "Eligibility" not in out  # counts only
    assert rx.main(["--dry-run"]) == 0 and _snapshot(world.qdrant) == before
    assert world.gate.seen == []


def test_apply_keeps_the_newest_points_of_each_page_and_deletes_the_older_ones(world):
    assert rx.main(["--apply"]) == 0
    kept = world.qdrant.payloads(scholarship_id=str(world.record.id))
    assert len(kept) == 3 and {p["retrieved_at"] for p in kept} == {NEW}
    assert {p["text"] for p in kept} == set(TEXTS)


def test_apply_adds_the_metadata_and_one_fresh_generation_per_page(world):
    rx.main(["--apply"])
    kept = world.qdrant.payloads(scholarship_id=str(world.record.id))
    assert all(p["degree_level"] == "PhD" and p["country"] == "FR" for p in kept)
    by_text = {p["text"]: p["section_type"] for p in kept}
    assert by_text[TEXTS[0]] == "eligibility" and by_text[TEXTS[1]] == "funding" and by_text[TEXTS[2]] == "other"
    assert len({p["generation"] for p in kept}) == 1 and kept[0]["generation"]
    assert world.qdrant.payloads(source_url="https://gone.example.test/") == []  # its record is gone: the orphan point is deleted


def test_apply_makes_no_embedding_and_no_generation_request(world):
    rx.main(["--apply"])
    assert world.gate.seen == []  # the gate would have failed the test on any request, so nothing was asked for


def test_a_second_apply_changes_nothing(world, capsys):
    rx.main(["--apply"])
    after_first = _snapshot(world.qdrant)
    world.qdrant.calls.clear()
    capsys.readouterr()
    assert rx.main(["--apply"]) == 0
    assert _snapshot(world.qdrant) == after_first and world.qdrant.calls == []
    out = capsys.readouterr().out
    assert "older points to delete: 0" in out and "without generation: 0" in out


def test_a_dry_run_after_apply_reports_a_clean_index(world, capsys):
    rx.main(["--apply"])
    capsys.readouterr()
    rx.main([])
    out = capsys.readouterr().out
    assert "older points to delete: 0" in out and "without generation: 0" in out and "without metadata: 0" in out
    assert "orphan points: 0" in out


def test_without_a_collection_it_reports_zero_and_does_nothing(db_session_factory, monkeypatch, capsys):
    import app.data.repositories.db as db_mod

    monkeypatch.setattr(db_mod, "SessionLocal", db_session_factory)
    empty = FakeQdrant(collection=False)
    monkeypatch.setattr(qdrant_client, "get_qdrant_client", lambda: empty)
    assert rx.main(["--apply"]) == 0
    assert "points: 0" in capsys.readouterr().out and empty.calls == []


def test_a_record_with_null_country_and_degree_is_clean_after_one_apply(world, db_session_factory, capsys):
    bare = Scholarship(name=f"Bare {uuid.uuid4().hex[:6]}", official_scholarship_url="https://b.example.test/x", country=None, degree_level=None)
    world.session.add(bare)
    world.session.commit()
    ids = [
        world.qdrant.add({"scholarship_id": str(bare.id), "source_url": "https://b.example.test/p", "text": text, "retrieved_at": NEW})
        for text in ("Eligibility: a degree is required.", "Contact us by post.")
    ]
    assert rx.main(["--apply"]) == 0
    for pid in ids:
        payload = world.qdrant.points[pid]["payload"]
        assert payload["section_type"] and payload["generation"]
        assert "degree_level" not in payload and "country" not in payload  # unknown is stored as absent, never as None
    capsys.readouterr()
    rx.main([])
    assert "points without metadata: 0" in capsys.readouterr().out
    world.qdrant.calls.clear()
    assert rx.main(["--apply"]) == 0
    assert world.qdrant.calls == []  # a second apply makes no Qdrant call at all


def test_apply_deletes_orphan_points_and_reports_them(world, capsys):
    rx.main([])
    assert "orphan points: 1" in capsys.readouterr().out
    assert rx.main(["--apply"]) == 0
    assert "points deleted: 4" in capsys.readouterr().out  # 3 stale points and 1 orphan
    assert world.orphan not in world.qdrant.points
    # a scholarship_id that is not a UUID can never match a record either: it is an orphan too
    junk = world.qdrant.add({"scholarship_id": "not-a-uuid", "source_url": "https://x.example.test/", "text": "junk", "retrieved_at": NEW})
    rx.main([])
    assert "orphan points: 1" in capsys.readouterr().out
    rx.main(["--apply"])
    assert "points deleted: 1" in capsys.readouterr().out and junk not in world.qdrant.points
    assert len(world.qdrant.payloads(scholarship_id=str(world.record.id))) == 3  # the record's own points are untouched
