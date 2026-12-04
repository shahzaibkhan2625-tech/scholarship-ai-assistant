"""004 T530 (FR-VERIFY-1, 3, 4, 11, SC-002, SC-006, SC-012): the official-page confirmation workflow.

Only the network, the provider client, the gate and Qdrant are fake (`tests/services/confirmation_world.py`); the
finder, the grounding, the repositories and the promotion are the real code, and `generate_text` / `embed_texts` are the
real functions, so the priority class the gate is asked for is the class the workflow really sets. Real (rolled-back) DB
with the Batch 2 revision applied."""

import httpx
import pytest

from app.core import llm_gate
from app.core.llm import LlmNotConfiguredError
from app.core.llm_gate import LlmBudgetDeferred, LlmQuotaExhausted, Priority, RequestType
from app.data.repositories import record_confirmation_repo as confirmation
from app.data.repositories import scholarship_repo, source_repo
from app.models.scholarship import LifecycleStatus, ScholarshipField, VerificationStatus
from app.models.source import SourceFetchLog, SourceStatus
from app.services import record_confirmation as rc
from tests.services.confirmation_world import DEADLINE_SENTENCE, GPA_QUOTE, NOW, World, close_world


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()
    close_world()


def _world(session, monkeypatch, **kw) -> World:
    return World(session, monkeypatch, **kw)


def _drain(world, **kw):
    kw.setdefault("now", NOW)
    return rc.drain_record_confirmation(world.session, fetch=world.fetch, sleep=world.sleep, **kw)


def _row(world, record):
    world.session.expire_all()
    return confirmation.get(world.session, record.id)


def _unchanged(world, record):
    r = world.refresh(record)
    assert r.verification_status == VerificationStatus.LISTED
    assert r.lifecycle_status == LifecycleStatus.UNVERIFIED
    assert r.last_verified_at is None
    assert r.official_scholarship_url == f"https://www.{world.host}"


# -- the happy path --------------------------------------------------------------------------------------------------------


def test_a_listed_record_with_one_found_page_is_fetched_extracted_grounded_stored_indexed_and_promoted(session, monkeypatch):
    world = _world(session, monkeypatch)
    [record] = world.records

    result = _drain(world)

    r = world.refresh(record)
    assert result.promoted == 1 and result.considered == 1
    assert r.verification_status == VerificationStatus.VERIFIED and r.lifecycle_status == LifecycleStatus.VERIFIED
    assert r.official_scholarship_url == world.page_url(record)  # replaced only on promotion
    assert r.last_verified_at == NOW
    assert r.deadline is not None and r.deadline.isoformat() == "2027-01-15"
    [requirement] = r.requirements
    assert requirement.key == "min_gpa" and requirement.value_status == "known" and requirement.evidence_snippet == GPA_QUOTE
    deadline_field = next(f for f in r.fields if f.key == "deadline")
    assert deadline_field.evidence_snippet == DEADLINE_SENTENCE
    row = _row(world, record)
    assert row.state == "promoted" and row.official_page_url == world.page_url(record) and row.attempts == 1
    assert row.confirmed_at == NOW and row.eligibility_grounded_count == 1 and row.deadline_kind == "date"


def test_every_provider_request_is_made_in_the_backfill_class(session, monkeypatch):
    world = _world(session, monkeypatch, records=2)
    _drain(world)
    # the extraction (generate) and the indexing of the fetched page (embed): all `backfill`, never anything else
    assert world.gate.classes() == {("generate", "backfill"), ("embed", "backfill")}
    assert all(priority == Priority.BACKFILL for _, priority in world.gate.seen)
    assert world.client.generate_calls == 2 and world.client.embed_calls == 2  # one extraction and one embedding per page


def test_the_found_page_is_indexed_from_that_page_and_not_from_the_listing(session, monkeypatch):
    world = _world(session, monkeypatch)
    [record] = world.records
    _drain(world)
    [(payloads, vectors)] = world.upserts
    assert {p["scholarship_id"] for p in payloads} == {str(record.id)}
    assert {p["source_url"] for p in payloads} == {world.page_url(record)}
    assert any("minimum GPA of 3.5" in p["text"] for p in payloads)


def test_the_listing_is_fetched_once_per_source_and_each_page_after_a_pause(session, monkeypatch):
    world = _world(session, monkeypatch, records=3)
    _drain(world)
    assert world.fetches.count(world.listing_url) == 1
    assert sorted(world.detail_fetches()) == sorted(world.page_url(r) for r in world.records)
    assert world.sleeps == [2, 2, 2]  # the source's own `min_request_delay_seconds`, before every page fetch


# -- no page found: stays listed, nothing guessed ---------------------------------------------------------------------------


def test_a_record_the_listing_does_not_link_stays_listed_with_no_provider_call(session, monkeypatch):
    world = _world(session, monkeypatch)
    [record] = world.records
    world.pages[world.listing_url] = "<html><body><ul><li>Something else entirely</li></ul></body></html>"
    result = _drain(world)
    row = _row(world, record)
    assert result.not_found == 1 and result.promoted == 0
    assert row.state == "not_found" and row.link_reason == "no_detail_link" and row.attempts == 0
    assert row.next_attempt_at is not None  # retried after a back-off, in case the listing changes
    assert world.generate_count() == 0 and world.client.generate_calls == 0 and world.detail_fetches() == []
    _unchanged(world, record)


def test_an_off_domain_link_is_never_followed(session, monkeypatch):
    world = _world(session, monkeypatch)
    [record] = world.records
    world.pages[world.listing_url] = (
        f'<html><body><ul><li><div>{record.name}</div><a href="https://elsewhere.example.net/p/x">go</a></li></ul></body></html>'
    )
    _drain(world)
    assert _row(world, record).link_reason == "off_domain_link"
    assert world.detail_fetches() == [] and world.generate_count() == 0
    _unchanged(world, record)


def test_a_record_whose_only_source_is_not_approved_is_not_fetched_at_all(session, monkeypatch):
    world = _world(session, monkeypatch, source_status="pending")
    [record] = world.records
    _drain(world)
    row = _row(world, record)
    assert row.state == "not_found" and row.last_reason == "source_not_approved"
    assert world.fetches == [] and world.generate_count() == 0
    _unchanged(world, record)


# -- the gate and the provider ---------------------------------------------------------------------------------------------


def test_a_gate_refusal_defers_the_record_stops_the_loop_and_counts_no_attempt(session, monkeypatch):
    world = _world(session, monkeypatch, records=2)
    retry = world.later(hours=3)
    world.gate.raise_on[RequestType.GENERATE] = LlmBudgetDeferred(retry)
    result = _drain(world)
    first, second = world.records
    row = _row(world, first)
    assert result.deferred == 1 and result.promoted == 0
    assert row.state == "deferred" and row.last_reason == "gate_deferred"
    assert row.next_attempt_at == retry and row.attempts == 0 and row.backoff_level == 0
    # the loop stopped: the second record was not even looked at
    assert _row(world, second) is None
    assert world.page_url(second) not in world.fetches
    _unchanged(world, first)
    _unchanged(world, second)


def test_quota_exhaustion_is_recorded_as_provider_quota_and_stops_the_loop(session, monkeypatch):
    world = _world(session, monkeypatch, records=2)
    retry = world.later(hours=9)
    world.gate.raise_on[RequestType.GENERATE] = LlmQuotaExhausted(retry_at=retry)
    result = _drain(world)
    first, second = world.records
    row = _row(world, first)
    assert result.provider_failed == 1
    assert row.state == "deferred" and row.last_reason == "provider_quota" and row.attempts == 1
    assert row.next_attempt_at == retry
    assert _row(world, second) is None
    _unchanged(world, first)


def test_an_outage_is_recorded_as_provider_error_and_stops_the_loop(session, monkeypatch):
    world = _world(session, monkeypatch, records=2)
    first, second = world.records
    world.reply_overrides[first.name] = httpx.ConnectError("connection refused")
    result = _drain(world)
    row = _row(world, first)
    assert result.provider_failed == 1
    assert row.last_reason == "provider_error" and row.attempts == 1
    assert _row(world, second) is None
    _unchanged(world, first)


def test_a_missing_provider_key_is_recorded_without_counting_an_attempt(session, monkeypatch):
    world = _world(session, monkeypatch, records=2)
    first, second = world.records

    def not_configured():
        raise LlmNotConfiguredError("GEMINI_API_KEY is not configured")

    monkeypatch.setattr("app.core.llm.get_gemini_client", not_configured)
    result = _drain(world)
    row = _row(world, first)
    assert row.last_reason == "provider_error" and row.attempts == 0  # the provider was never reached
    assert result.provider_failed == 1 and _row(world, second) is None
    _unchanged(world, first)


def test_an_unparseable_reply_is_provider_parse_and_the_loop_continues(session, monkeypatch):
    world = _world(session, monkeypatch, records=2)
    first, second = world.records
    world.reply_overrides[first.name] = "this is not json"
    result = _drain(world)
    row = _row(world, first)
    assert row.last_reason == "provider_parse" and row.attempts == 1 and row.state == "deferred"
    assert row.next_attempt_at is not None
    assert world.refresh(second).verification_status == VerificationStatus.VERIFIED  # the second record was processed
    assert result.promoted == 1 and result.provider_failed == 1
    _unchanged(world, first)


# -- fetch failures never touch source health ------------------------------------------------------------------------------


def test_a_page_fetch_failure_is_fetch_failed_with_back_off_and_does_not_touch_source_health(session, monkeypatch):
    world = _world(session, monkeypatch)
    [record] = world.records
    world.fetch_failures.add(world.page_url(record))
    logs_before = session.query(SourceFetchLog).filter_by(source_id=world.source.id).count()
    result = _drain(world)
    row = _row(world, record)
    assert result.fetch_failed == 1
    assert row.state == "fetch_failed" and row.last_reason == "fetch_error" and row.attempts == 0
    assert row.next_attempt_at is not None and row.backoff_level == 1
    assert world.generate_count() == 0
    source = source_repo.get_source_any_status(session, world.source.id)
    assert source.status == SourceStatus.ACTIVE
    assert session.query(SourceFetchLog).filter_by(source_id=world.source.id).count() == logs_before  # no health row
    _unchanged(world, record)


def test_a_listing_fetch_failure_fails_every_record_of_that_source_the_same_way(session, monkeypatch):
    world = _world(session, monkeypatch, records=2)
    world.fetch_failures.add(world.listing_url)
    result = _drain(world)
    assert result.fetch_failed == 2
    assert {_row(world, r).state for r in world.records} == {"fetch_failed"}
    assert world.detail_fetches() == [] and world.generate_count() == 0
    assert source_repo.get_source_any_status(session, world.source.id).status == SourceStatus.ACTIVE


# -- not qualified: the record stays listed, the grounded facts are kept ----------------------------------------------------


def test_a_truncated_page_never_promotes_but_its_grounded_facts_are_stored(session, monkeypatch):
    world = _world(session, monkeypatch, page_extra="<p>" + "padding words " * 2000 + "</p>")
    world.rebuild_pages()
    [record] = world.records
    result = _drain(world)
    row = _row(world, record)
    r = world.refresh(record)
    assert result.not_qualified == 1
    assert row.state == "not_qualified" and row.last_reason == "page_truncated" and row.truncated is True
    assert r.verification_status == VerificationStatus.LISTED and r.lifecycle_status == LifecycleStatus.UNVERIFIED
    assert r.official_scholarship_url == f"https://www.{world.host}"  # replaced only on promotion
    assert [q.key for q in r.requirements] == ["min_gpa"]  # what grounded is kept, with its evidence
    assert r.last_verified_at == NOW


def test_a_missing_deadline_is_not_qualified_with_that_reason(session, monkeypatch):
    world = _world(session, monkeypatch)
    [record] = world.records
    reply = world.standard_reply(record)
    reply.update(deadline=None, deadline_kind=None, deadline_evidence=None)
    import json

    world.reply_overrides[record.name] = json.dumps(reply)
    _drain(world)
    row = _row(world, record)
    r = world.refresh(record)
    assert row.state == "not_qualified" and row.last_reason == "no_deadline"
    assert r.verification_status == VerificationStatus.LISTED and r.deadline is None
    assert [q.key for q in r.requirements] == ["min_gpa"]
    assert row.eligibility_grounded_count == 1 and row.deadline_kind is None


def test_no_grounded_eligibility_is_not_qualified_but_a_grounded_deadline_is_kept(session, monkeypatch):
    import json

    world = _world(session, monkeypatch)
    [record] = world.records
    reply = world.standard_reply(record)
    reply["requirements"][0]["evidence"] = "a minimum GPA of 4.0 is needed"  # not on the page
    world.reply_overrides[record.name] = json.dumps(reply)
    _drain(world)
    row = _row(world, record)
    r = world.refresh(record)
    assert row.state == "not_qualified" and row.last_reason == "no_eligibility" and row.eligibility_grounded_count == 0
    assert r.verification_status == VerificationStatus.LISTED and r.requirements == []
    assert r.deadline is not None and r.deadline.isoformat() == "2027-01-15"
    assert any(f.key == "deadline" for f in r.fields)


def test_the_model_cannot_promote_a_record_by_labelling_its_own_output(session, monkeypatch):
    import json

    world = _world(session, monkeypatch)
    [record] = world.records
    reply = world.standard_reply(record)
    reply["requirements"][0].update(evidence="a quote that is not on the page", value_status="known", confidence="verified")
    reply["deadline_evidence"] = "closes next Tuesday"  # not on the page either
    world.reply_overrides[record.name] = json.dumps(reply)
    _drain(world)
    assert world.refresh(record).verification_status == VerificationStatus.LISTED
    assert world.refresh(record).requirements == []


def test_a_not_qualified_page_that_has_not_changed_is_not_extracted_again(session, monkeypatch):
    import json

    world = _world(session, monkeypatch)
    [record] = world.records
    reply = world.standard_reply(record)
    reply.update(deadline=None, deadline_kind=None, deadline_evidence=None)
    world.reply_overrides[record.name] = json.dumps(reply)
    _drain(world)
    attempts = _row(world, record).attempts
    generates = world.generate_count()
    _drain(world, now=world.later(days=3))  # due again: the page is fetched but its fingerprint is the same
    assert world.generate_count() == generates
    assert _row(world, record).attempts == attempts
    assert world.detail_fetches().count(world.page_url(record)) == 2
    assert _row(world, record).state == "not_qualified" and _row(world, record).next_attempt_at is not None


# -- failure safety --------------------------------------------------------------------------------------------------------


def test_an_exception_while_storing_leaves_the_record_untouched_and_the_pass_continues(session, monkeypatch):
    world = _world(session, monkeypatch, records=2)
    first, second = world.records
    real = scholarship_repo.store_confirmed_facts
    calls = []

    def exploding(db, scholarship_id, *args, **kwargs):
        calls.append(scholarship_id)
        if scholarship_id == first.id:
            raise RuntimeError("database went away")
        return real(db, scholarship_id, *args, **kwargs)

    monkeypatch.setattr(scholarship_repo, "store_confirmed_facts", exploding)
    result = _drain(world)
    assert result.errors == 1
    _unchanged(world, first)
    assert world.refresh(first).requirements == [] and world.refresh(first).deadline is None
    assert world.refresh(second).verification_status == VerificationStatus.VERIFIED
    assert len(calls) == 2


def test_only_listed_records_are_looked_at_and_a_verified_record_is_never_touched(session, monkeypatch):
    world = _world(session, monkeypatch, records=2)
    first, second = world.records
    first_row = world.refresh(first)
    first_row.verification_status = VerificationStatus.VERIFIED
    first_row.lifecycle_status = LifecycleStatus.VERIFIED
    session.commit()
    result = _drain(world)
    assert result.considered == 1 and world.generate_count() == 1
    assert world.page_url(first) not in world.fetches
    assert world.refresh(second).verification_status == VerificationStatus.VERIFIED


def test_the_limit_bounds_how_many_records_a_pass_looks_at(session, monkeypatch):
    world = _world(session, monkeypatch, records=3)
    result = _drain(world, limit=1)
    assert result.considered == 1 and world.generate_count() == 1
    assert sum(1 for r in world.records if world.refresh(r).verification_status == VerificationStatus.VERIFIED) == 1


def test_the_default_limit_is_the_confirm_batch_setting(session, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "confirm_batch", 2)
    world = _world(session, monkeypatch, records=3)
    assert _drain(world).considered == 2


def test_nothing_due_means_no_network_and_no_provider(session, monkeypatch):
    world = _world(session, monkeypatch, records=0)
    result = _drain(world)
    assert result.considered == 0
    assert world.fetches == [] and world.gate.seen == []


def test_the_priority_class_is_restored_after_a_pass(session, monkeypatch):
    world = _world(session, monkeypatch)
    _drain(world)
    assert llm_gate.current_priority() is None  # the backfill scope did not leak out of the step


def test_a_second_pass_does_nothing_for_a_promoted_record(session, monkeypatch):
    world = _world(session, monkeypatch)
    _drain(world)
    generates = world.generate_count()
    result = _drain(world, now=world.later(days=1))
    assert result.considered == 0 and world.generate_count() == generates


def test_a_deferred_record_is_not_due_before_its_retry_time_and_is_again_afterwards(session, monkeypatch):
    world = _world(session, monkeypatch)
    [record] = world.records
    retry = world.later(hours=3)
    world.gate.raise_on[RequestType.GENERATE] = LlmBudgetDeferred(retry)
    _drain(world)
    world.gate.raise_on.clear()
    assert _drain(world, now=world.later(hours=2)).considered == 0
    assert _drain(world, now=world.later(hours=3, minutes=1)).promoted == 1
    assert world.refresh(record).verification_status == VerificationStatus.VERIFIED
