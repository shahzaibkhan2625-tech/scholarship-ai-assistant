"""004 T532 (FR-VERIFY-3, FR-PROC-1, OQ-9): the operator CLI `python -m app.services.record_confirmation`.

Starts at `record_confirmation.main([...])`. `status` prints counts per state and reason class only (no names, no URLs, no
page text). `dry-run` is HTTP only: no provider request and no write; per source it prints how many due records have a
findable page and how many do not, by reason class. `run --limit N` is the same code path as the scheduler step, inside the
gate under the backfill class. Only the network, the provider client, the gate and Qdrant are fake."""

import re

import pytest

from app.core import llm_gate
from app.data.repositories import record_confirmation_repo as confirmation
from app.models.record_confirmation import RecordConfirmation
from app.models.scholarship import VerificationStatus
from app.services import record_confirmation as rc
from tests.services.confirmation_world import NOW, World, close_world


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


def _wire(world, monkeypatch):
    monkeypatch.setattr(rc, "fetch_url", world.fetch)
    monkeypatch.setattr(rc, "_sleep", world.sleep)
    # the CLI installs the real database-backed gate; the tests keep their recording gate
    monkeypatch.setattr(rc, "_install_gate", lambda: None)


def _no_leaks(world, text: str) -> None:
    assert world.host not in text and "https://" not in text and "http://" not in text
    for record in world.records:
        assert record.name not in text and not re.search(rf"\b{re.escape(world.slug(record))}\b", text.replace(world.host, ""))
    assert "GPA" not in text and "Eligibility" not in text  # no page text


def _row_count(session) -> int:
    session.expire_all()
    return session.query(RecordConfirmation).count()


# -- status ----------------------------------------------------------------------------------------------------------------


def test_status_prints_counts_per_state_and_reason_class_only(session, monkeypatch, capsys):
    world = World(session, monkeypatch, records=3)
    _wire(world, monkeypatch)
    # one record without a link (no_detail_link), one promoted, one not qualified for lack of a deadline
    first, second, third = world.records
    world.pages[world.listing_url] = world.pages[world.listing_url].replace(f'<a href="/p/{world.slug(first)}"><i></i></a>', "")
    import json

    reply = world.standard_reply(third)
    reply.update(deadline=None, deadline_kind=None, deadline_evidence=None)
    world.reply_overrides[third.name] = json.dumps(reply)
    rc.drain_record_confirmation(session, now=NOW, fetch=world.fetch, sleep=world.sleep)
    capsys.readouterr()

    assert rc.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "state promoted: 1" in out and "state not_found: 1" in out and "state not_qualified: 1" in out
    assert "reason no_detail_link: 1" in out and "reason no_deadline: 1" in out
    assert "listed records: 2" in out  # the two that are still listed
    _no_leaks(world, out)


def test_status_changes_nothing(session, monkeypatch, capsys):
    world = World(session, monkeypatch)
    _wire(world, monkeypatch)
    before = _row_count(session)
    assert rc.main(["status"]) == 0
    assert _row_count(session) == before and world.fetches == [] and world.gate.seen == []


# -- dry-run ---------------------------------------------------------------------------------------------------------------


def test_dry_run_makes_no_provider_request_and_writes_nothing(session, monkeypatch, capsys):
    world = World(session, monkeypatch, records=2)
    _wire(world, monkeypatch)
    before_rows = _row_count(session)
    assert rc.main(["dry-run"]) == 0
    assert world.gate.seen == [] and world.client.generate_calls == 0 and world.client.embed_calls == 0  # no provider
    assert world.upserts == []  # nothing indexed
    assert world.fetches == [world.listing_url]  # HTTP only, and only the listing page: once for the source
    assert _row_count(session) == before_rows  # nothing written: not even a lazily created row
    for record in world.records:
        assert world.refresh(record).verification_status == VerificationStatus.LISTED
        assert world.refresh(record).last_verified_at is None


def test_dry_run_prints_per_source_counts_by_reason_class(session, monkeypatch, capsys):
    world = World(session, monkeypatch, records=4)
    _wire(world, monkeypatch)
    a, b, c, d = world.records
    page = world.pages[world.listing_url]
    page = page.replace(f'<a href="/p/{world.slug(b)}"><i></i></a>', "")  # no link
    page = page.replace(f'href="/p/{world.slug(c)}"', 'href="https://elsewhere.example.net/x"')  # off domain
    page = page.replace(f'href="/p/{world.slug(d)}"', 'href="/news/d"')  # outside the allowed prefix /p/
    world.pages[world.listing_url] = page

    assert rc.main(["dry-run"]) == 0
    out = capsys.readouterr().out
    assert "dry run" in out and "no provider request" in out
    [line] = [ln for ln in out.splitlines() if ln.startswith("source ")]
    for fragment in ("found=1", "no_detail_link=1", "off_domain_link=1", "outside_prefix=1"):
        assert fragment in line, line
    assert line.startswith(f"source www.{world.host}:")
    _no_leaks_except_domain(world, out)


def _no_leaks_except_domain(world, text: str) -> None:
    assert "https://" not in text and "http://" not in text
    for record in world.records:
        assert record.name not in text and not re.search(rf"\b{re.escape(world.slug(record))}\b", text.replace(world.host, ""))


def test_dry_run_reports_an_unreachable_listing(session, monkeypatch, capsys):
    world = World(session, monkeypatch, records=2)
    _wire(world, monkeypatch)
    world.fetch_failures.add(world.listing_url)
    assert rc.main(["dry-run"]) == 0
    assert "listing_unreachable=2" in capsys.readouterr().out
    assert world.gate.seen == []


def test_dry_run_with_nothing_due_says_so(session, monkeypatch, capsys):
    world = World(session, monkeypatch, records=0)
    _wire(world, monkeypatch)
    assert rc.main(["dry-run"]) == 0
    out = capsys.readouterr().out
    assert not [ln for ln in out.splitlines() if ln.startswith("source ")] or "nothing due" in out
    assert world.fetches == [] and world.gate.seen == []


# -- run -------------------------------------------------------------------------------------------------------------------


def test_run_is_the_scheduler_step_under_the_backfill_class(session, monkeypatch, capsys):
    world = World(session, monkeypatch, records=3)
    _wire(world, monkeypatch)
    assert rc.main(["run", "--limit", "2"]) == 0
    out = capsys.readouterr().out
    verified = [r for r in world.records if world.refresh(r).verification_status == VerificationStatus.VERIFIED]
    assert len(verified) == 2  # --limit bounds the pass
    assert world.gate.classes() == {("generate", "backfill"), ("embed", "backfill")}
    assert out.startswith("run: ") and "considered=2" in out and "promoted=2" in out
    _no_leaks(world, out)


def test_run_without_a_limit_uses_the_confirm_batch_setting(session, monkeypatch, capsys):
    from app.core.config import settings

    monkeypatch.setattr(settings, "confirm_batch", 1)
    world = World(session, monkeypatch, records=2)
    _wire(world, monkeypatch)
    assert rc.main(["run"]) == 0
    assert "considered=1" in capsys.readouterr().out


def test_run_installs_the_gate_before_any_request(session, monkeypatch, capsys):
    world = World(session, monkeypatch)
    monkeypatch.setattr(rc, "fetch_url", world.fetch)
    monkeypatch.setattr(rc, "_sleep", world.sleep)
    installed = []
    monkeypatch.setattr(rc, "_install_gate", lambda: installed.append(len(world.gate.seen)))
    assert rc.main(["run"]) == 0
    assert installed == [0]  # the gate is installed first, then the pass runs


def test_run_honours_a_refusing_gate(session, monkeypatch, capsys):
    from app.core.llm_gate import LlmBudgetDeferred, RequestType

    world = World(session, monkeypatch)
    _wire(world, monkeypatch)
    world.gate.raise_on[RequestType.GENERATE] = LlmBudgetDeferred(world.later(hours=2))
    assert rc.main(["run"]) == 0
    out = capsys.readouterr().out
    assert "deferred=1" in out and "promoted" not in out
    [record] = world.records
    assert world.refresh(record).verification_status == VerificationStatus.LISTED
    assert confirmation.get(session, record.id).state == "deferred"


def test_an_unknown_command_or_a_missing_one_is_refused(capsys):
    with pytest.raises(SystemExit):
        rc.main([])
    with pytest.raises(SystemExit):
        rc.main(["explode"])


# -- 006 T652 (SC-004): dry-run also shows what a page set could add to each not-qualified record -------------------------


def _not_qualified_world(session, monkeypatch):
    """One record whose own page lacked a deadline and eligibility at the last run, and has two sibling pages."""
    from tests.services.pageset_world import PageSetWorld

    world = PageSetWorld(session, monkeypatch)
    [record] = world.records
    confirmation.record_outcome(
        session, record.id, state="not_qualified", now=NOW, last_reason="no_deadline",
        official_page_url=world.page_url(record), deadline_kind=None, eligibility_grounded_count=0,
    )
    session.commit()
    _wire(world, monkeypatch)
    return world, record


def test_dry_run_lists_the_siblings_of_a_not_qualified_record_and_what_they_could_supply(session, monkeypatch, capsys):
    world, record = _not_qualified_world(session, monkeypatch)
    assert rc.main(["dry-run"]) == 0
    out = capsys.readouterr().out
    [line] = [ln for ln in out.splitlines() if ln.startswith("record ")]
    assert line == f"record {record.id}: siblings=eligibility,apply could_supply=eligibility,deadline"
    _no_leaks_except_domain(world, out)


def test_dry_run_fetches_the_intro_page_only_and_asks_the_gate_for_nothing(session, monkeypatch, capsys):
    world, record = _not_qualified_world(session, monkeypatch)
    before = confirmation.get(session, record.id).last_attempt_at
    assert rc.main(["dry-run"]) == 0
    assert world.gate.seen == [] and world.client.generate_calls == 0 and world.upserts == []
    assert [u for u in world.detail_fetches()] == [world.page_url(record)]  # never a sibling
    session.expire_all()
    assert confirmation.get(session, record.id).last_attempt_at == before  # nothing written


def test_dry_run_names_only_the_facts_that_are_still_missing(session, monkeypatch, capsys):
    world, record = _not_qualified_world(session, monkeypatch)
    row = confirmation.get(session, record.id)
    row.eligibility_grounded_count = 1
    session.commit()
    assert rc.main(["dry-run"]) == 0
    assert "could_supply=deadline\n" in capsys.readouterr().out


def test_dry_run_says_so_when_the_intro_page_cannot_be_fetched(session, monkeypatch, capsys):
    world, record = _not_qualified_world(session, monkeypatch)
    world.fetch_failures.add(world.page_url(record))
    assert rc.main(["dry-run"]) == 0
    assert f"record {record.id}: page_unreachable" in capsys.readouterr().out


# -- 006 P-19: the two deadline counts are always in the status output -----------------------------------------------------


def test_status_prints_both_sibling_deadline_counts_even_when_zero(session, monkeypatch, capsys):
    world = World(session, monkeypatch)
    _wire(world, monkeypatch)
    assert rc.main(["status"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "sibling_deadline_old_cycle_ignored: 0" in lines and "sibling_deadline_conflict: 0" in lines


def test_status_counts_old_cycle_dates_and_conflicts_after_a_run(session, monkeypatch, capsys):
    from tests.services.pageset_world import PageSetWorld

    old = PageSetWorld(session, monkeypatch, intro_body="<p>The deadline was 10 January 2026.</p>")
    clash = PageSetWorld(session, monkeypatch, intro_body="<p>The deadline is 28 February 2027.</p>")
    pages = {**old.pages, **clash.pages}
    llm_gate.install_gate(clash.gate)

    def reply(prompt):
        return old.reply(prompt) if old.records[0].name in prompt else clash.reply(prompt)

    clash.client.world = type("Both", (), {"reply": staticmethod(reply)})()
    monkeypatch.setattr(clash, "pages", pages)
    rc.drain_record_confirmation(session, now=NOW, fetch=clash.fetch, sleep=clash.sleep)
    _wire(clash, monkeypatch)
    capsys.readouterr()
    assert rc.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "sibling_deadline_old_cycle_ignored: 1" in out and "sibling_deadline_conflict: 1" in out
    _no_leaks(clash, out)
