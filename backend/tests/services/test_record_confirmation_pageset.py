"""006 T649 (FR-PAGES-1..7, FR-PROC-3, SC-001): the confirmation step builds, reads and grounds a record's page set.

Also case (h), the deadline ladder of plan P-19 (deviation N-12): pages that disagree about the deadline block the
promotion; the scan never supplies a date. Real (rolled-back) database; only the network, the provider client, the gate
and Qdrant are fake."""

import json
from datetime import date
from pathlib import Path

import pytest

from app.core import llm_gate
from app.core.config import settings
from app.data.repositories import record_confirmation_repo as confirmation
from app.data.repositories import record_page_repo, scholarship_repo
from app.models.scholarship import LifecycleStatus, VerificationStatus
from app.services import record_confirmation as rc
from tests.services.confirmation_world import DEADLINE_SENTENCE, GPA_QUOTE, NOW, World, close_world
from tests.services.pageset_world import APPLY_FILE, ELIGIBILITY_FILE, OVERVIEW, PageSetWorld, next_day

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "hec"


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()
    close_world()
    llm_gate.install_usage_recorder(None)


def _drain(world, **kw):
    kw.setdefault("now", NOW)
    return rc.drain_record_confirmation(world.session, fetch=world.fetch, sleep=world.sleep, **kw)


def _row(world, record):
    world.session.expire_all()
    return confirmation.get(world.session, record.id)


def _pages(world, record):
    world.session.expire_all()
    return record_page_repo.list_for(world.session, record.id)


def _field(world, record, key):
    world.session.expire_all()
    return scholarship_repo.field_row(world.session, record.id, key)


def _listed(world, record):
    r = world.refresh(record)
    assert r.verification_status == VerificationStatus.LISTED
    assert r.lifecycle_status == LifecycleStatus.UNVERIFIED
    return r


# -- (a) the whole set ------------------------------------------------------------------------------------------------------


def test_a_complete_set_verifies_the_record_with_one_request_and_names_each_facts_page(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch)
    [record] = world.records

    result = _drain(world)

    r = world.refresh(record)
    assert result.promoted == 1 and r.verification_status == VerificationStatus.VERIFIED
    assert r.official_scholarship_url == world.page_url(record)  # the intro page, replaced on promotion (OQ-2)
    assert world.client.generate_calls == 1
    [requirement] = r.requirements
    assert requirement.evidence_url == world.sibling_url(record, ELIGIBILITY_FILE)
    assert _field(world, record, "deadline").evidence_url == world.sibling_url(record, APPLY_FILE)
    assert [(p.position, p.role, p.outcome, p.url) for p in _pages(world, record)] == [
        (0, "intro", "fetched", world.page_url(record)),
        (1, "eligibility", "fetched", world.sibling_url(record, ELIGIBILITY_FILE)),
        (2, "apply", "fetched", world.sibling_url(record, APPLY_FILE)),
    ]
    assert all(p.fingerprint and p.fetched_at == NOW for p in _pages(world, record))
    row = _row(world, record)
    assert row.state == "promoted" and row.pages_fetched == 3 and row.pages_skipped == 0 and row.page_set_fingerprint
    [prompt] = world.prompts
    assert "=== PAGE 1 (intro)" in prompt and "=== PAGE 3 (apply)" in prompt


def test_each_sibling_fetch_is_paced_by_the_sources_delay(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch)
    _drain(world)
    assert world.sleeps == [2, 2, 2]  # the intro and the two siblings


def test_the_real_azs_pages_are_read_as_one_set(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch, siblings={})
    [record] = world.records

    def _html(name):
        text = (FIXTURES / name).read_text(encoding="utf-8")
        return text.replace("/english/scholarshipsgrants/lao/AZS/Pages/", world.directory(record))

    world.pages[world.page_url(record)] = _html("azs_intro.html").replace("<body>", f"<body><h1>{record.name}</h1>")
    world.pages[world.sibling_url(record, ELIGIBILITY_FILE)] = _html("azs_eligibility.html")
    world.pages[world.sibling_url(record, "How-to-Apply.aspx")] = _html("azs_how_to_apply.html")
    quota = "providing three (3) scholarship slots for Pakistan/AJ&K national in bachelor, master and doctoral"
    reply = world.standard_reply(record)
    reply.update(
        deadline="2026-03-20", deadline_evidence="The last date for the application submission is 20 March 2026",
        requirements=[{"category": "nationality", "key": "nationality", "value": "Pakistan/AJ&K", "evidence": quota}],
    )
    world.reply_overrides[record.name] = json.dumps(reply)

    _drain(world)

    assert [p.role for p in _pages(world, record)] == ["intro", "eligibility", "apply"]
    r = world.refresh(record)
    assert r.deadline == date(2026, 3, 20) and r.requirements[0].evidence_url == world.page_url(record)
    assert r.verification_status == VerificationStatus.VERIFIED  # the intro and How to Apply state the same date


# -- (b), (i), (j) partial sets --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("removed, reason", [(ELIGIBILITY_FILE, "no_eligibility"), (APPLY_FILE, "no_deadline")])
def test_without_the_page_that_states_a_fact_the_record_stays_listed(session, monkeypatch, removed, reason):
    world = PageSetWorld(session, monkeypatch)
    del world.siblings[removed]
    world.rebuild_pages()
    [record] = world.records
    _drain(world)
    _listed(world, record)
    assert _row(world, record).state == "not_qualified" and _row(world, record).last_reason == reason


def test_a_partial_set_is_promoted_when_both_facts_came_from_fetched_pages(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch, siblings={
        ELIGIBILITY_FILE: ("Eligibility Criteria", "<p>Eligibility: applicants need a minimum GPA of 3.5.</p>"),
        APPLY_FILE: ("How To Apply", f"<p>{DEADLINE_SENTENCE}</p>"),
        "Financial-Support.aspx": ("Financial Support", "<p>Money.</p>"),
    })
    [record] = world.records
    world.fetch_failures.add(world.sibling_url(record, "Financial-Support.aspx"))
    _drain(world)
    assert world.refresh(record).verification_status == VerificationStatus.VERIFIED
    assert [p.outcome for p in _pages(world, record)] == ["fetched", "fetched", "fetched", "fetch_failed"]


def test_a_programme_with_no_deadline_page_stays_listed(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch, siblings={
        "Criteria.aspx": ("Criteria", "<p>Eligibility: applicants need a minimum GPA of 3.5.</p>"),
        "Benefits.aspx": ("Benefits", "<p>A monthly stipend.</p>"),
    })
    [record] = world.records
    _drain(world)
    _listed(world, record)
    assert _row(world, record).last_reason == "no_deadline"


# -- (c) size --------------------------------------------------------------------------------------------------------------


def test_a_truncated_page_blocks_promotion(session, monkeypatch):
    monkeypatch.setattr(settings, "confirm_model_input_chars", 1000)
    world = PageSetWorld(session, monkeypatch, intro_body=f"<p>{DEADLINE_SENTENCE} minimum GPA of 3.5</p><p>{'x ' * 600}</p>")
    [record] = world.records
    _drain(world)
    _listed(world, record)
    row = _row(world, record)
    assert row.truncated and row.last_reason == "page_truncated" and row.pages_skipped == 2
    assert [(p.role, p.outcome, p.truncated) for p in _pages(world, record)] == [
        ("intro", "fetched", True), ("eligibility", "skipped_size", False), ("apply", "skipped_size", False),
    ]


def test_a_page_that_does_not_fit_is_left_out_whole_and_the_reason_is_stored(session, monkeypatch):
    monkeypatch.setattr(settings, "confirm_model_input_chars", 1000)
    world = PageSetWorld(session, monkeypatch, siblings={
        ELIGIBILITY_FILE: ("Eligibility Criteria", "<p>Eligibility: applicants need a minimum GPA of 3.5.</p>"),
        APPLY_FILE: ("How To Apply", f"<p>{'y ' * 600}{DEADLINE_SENTENCE}</p>"),
    })
    [record] = world.records
    _drain(world)
    _listed(world, record)
    assert [p.outcome for p in _pages(world, record)] == ["fetched", "fetched", "skipped_size"]
    assert _row(world, record).last_reason == "page_set_size" and not _row(world, record).truncated
    assert DEADLINE_SENTENCE not in world.prompts[0]


# -- (d), (e) what is never fetched ----------------------------------------------------------------------------------------


def test_a_link_to_another_host_or_outside_the_prefixes_is_never_fetched_and_is_recorded(session, monkeypatch):
    other = '<a href="https://elsewhere.example.net/p/Eligibility.aspx">Eligibility</a><a href="/news/How-To-Apply.aspx">How To Apply</a>'
    world = PageSetWorld(session, monkeypatch, siblings={}, extra_links=other,
                         intro_body=f"<p>{OVERVIEW}</p>")
    [record] = world.records
    _drain(world)
    assert world.detail_fetches() == [world.page_url(record)]
    excluded = {(p.url, p.outcome) for p in _pages(world, record)[1:]}
    assert excluded == {
        ("https://elsewhere.example.net/p/Eligibility.aspx", "not_included"),
        (f"https://www.{world.host}/news/How-To-Apply.aspx", "not_included"),
    }
    assert _row(world, record).last_reason == "page_set_partial"


def test_a_sibling_that_redirects_off_the_host_is_not_read(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch)
    [record] = world.records
    real = world.fetch

    def redirecting(url, headers=None):
        result = real(url, headers)
        if url == world.sibling_url(record, APPLY_FILE):
            from dataclasses import replace

            return replace(result, final_url="https://elsewhere.example.net/landing")
        return result

    rc.drain_record_confirmation(session, now=NOW, fetch=redirecting, sleep=world.sleep)
    _listed(world, record)
    assert [p.outcome for p in _pages(world, record)] == ["fetched", "fetched", "fetch_failed"]


def test_siblings_beyond_the_cap_are_recorded_and_not_fetched(session, monkeypatch):
    monkeypatch.setattr(settings, "confirm_max_pages", 2)
    world = PageSetWorld(session, monkeypatch)
    [record] = world.records
    _drain(world)
    assert world.sibling_url(record, APPLY_FILE) not in world.fetches
    assert [(p.role, p.outcome) for p in _pages(world, record)] == [
        ("intro", "fetched"), ("eligibility", "fetched"), ("apply", "skipped_cap"),
    ]
    assert _row(world, record).pages_skipped == 1


def test_a_cap_of_one_reads_the_intro_page_only(session, monkeypatch):
    monkeypatch.setattr(settings, "confirm_max_pages", 1)
    world = PageSetWorld(session, monkeypatch)
    [record] = world.records
    _drain(world)
    assert world.detail_fetches() == [world.page_url(record)]
    assert world.prompts[0].startswith("Official scholarship page (source:")


# -- (f) unchanged set -----------------------------------------------------------------------------------------------------


def test_an_unchanged_set_that_did_not_qualify_makes_no_second_request(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch)
    del world.siblings[APPLY_FILE]
    world.rebuild_pages()
    [record] = world.records
    _drain(world)
    attempts, reason = _row(world, record).attempts, _row(world, record).last_reason
    _drain(world, now=next_day())
    assert world.client.generate_calls == 1
    row = _row(world, record)
    assert row.attempts == attempts and row.state == "not_qualified" and row.last_reason == reason


def test_a_changed_sibling_page_is_read_again(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch)
    del world.siblings[APPLY_FILE]
    world.rebuild_pages()
    [record] = world.records
    _drain(world)
    url = world.sibling_url(record, ELIGIBILITY_FILE)
    world.pages[url] = world.pages[url].replace("</body>", f"<p>{DEADLINE_SENTENCE}</p></body>")
    _drain(world, now=next_day())
    assert world.client.generate_calls == 2
    assert world.refresh(record).verification_status == VerificationStatus.VERIFIED


# -- (g) a sibling fetch failure -------------------------------------------------------------------------------------------


def test_a_failed_sibling_fetch_leaves_a_partial_set_and_changes_nothing_else(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch)
    [record] = world.records
    world.fetch_failures.add(world.sibling_url(record, APPLY_FILE))
    result = _drain(world)
    r = _listed(world, record)
    assert r.closing_status is None and [q.key for q in r.requirements] == ["min_gpa"]  # what did ground is kept
    assert result.not_qualified == 1 and result.fetch_failed == 0
    assert _row(world, record).last_reason == "sibling_fetch_failed"
    assert _pages(world, record)[-1].outcome == "fetch_failed" and _pages(world, record)[-1].fingerprint is None


# -- (h) plan P-19: the deadline ladder ------------------------------------------------------------------------------------


def _with_apply_text(session, monkeypatch, extra: str):
    world = PageSetWorld(session, monkeypatch, intro_body=f"<p>{extra}</p>")
    return world, world.records[0]


@pytest.mark.parametrize(
    "extra",
    [
        "The deadline is January 15, 2027.",  # step 1: the same date in another format
        "Applicants must be below 35 years on 15 September 2027.",  # step 1: a date, but no deadline phrase
    ],
)
def test_ladder_step_1_agreeing_pages_are_promoted(session, monkeypatch, extra):
    world, record = _with_apply_text(session, monkeypatch, extra)
    _drain(world)
    assert world.refresh(record).verification_status == VerificationStatus.VERIFIED
    assert _field(world, record, "sibling_deadline_old_cycle_ignored") is None


def test_ladder_step_2_an_old_cycle_date_is_ignored_and_counted(session, monkeypatch):
    sentence = "The deadline of the previous round was 10 January 2026."
    world, record = _with_apply_text(session, monkeypatch, sentence)
    _drain(world)
    r = world.refresh(record)
    assert r.verification_status == VerificationStatus.VERIFIED and r.deadline == date(2027, 1, 15)
    ignored = _field(world, record, "sibling_deadline_old_cycle_ignored")
    [entry] = ignored.value
    assert entry["value"] == "2026-01-10" and entry["evidence_url"] == world.page_url(record)
    assert entry["evidence_snippet"].endswith(sentence)  # flattened page text: the heading runs into the sentence
    assert rc.status_report(session)["sibling_deadline_old_cycle_ignored"] == 1
    assert rc.status_report(session)["sibling_deadline_conflict"] == 0


def test_ladder_step_3_a_different_date_blocks_promotion_and_keeps_both_values(session, monkeypatch):
    sentence = "The deadline is 28 February 2027."
    world, record = _with_apply_text(session, monkeypatch, sentence)
    result = _drain(world)
    r = world.refresh(record)
    assert result.promoted == 0 and r.verification_status == VerificationStatus.CONFLICTING
    assert r.deadline is None  # the scan never supplies a date, and neither side is picked
    assert r.lifecycle_status == LifecycleStatus.UNVERIFIED
    field = _field(world, record, "deadline")
    assert field.value_status == "conflicting"
    kept = {v["value"]: (v["evidence_url"], v["evidence_snippet"]) for v in field.value}
    assert set(kept) == {"2027-01-15", "2027-02-28"}
    assert kept["2027-01-15"] == (world.sibling_url(record, APPLY_FILE), DEADLINE_SENTENCE)  # the model's, with its quote
    other_url, other_quote = kept["2027-02-28"]
    assert other_url == world.page_url(record) and other_quote.endswith(sentence)
    assert _row(world, record).last_reason == "sibling_deadline_conflict"
    assert rc.status_report(session)["sibling_deadline_conflict"] == 1


def test_the_boundary_just_under_nine_months_is_a_conflict_in_the_step(session, monkeypatch):
    world, record = _with_apply_text(session, monkeypatch, "The deadline was 16 April 2026.")
    _drain(world)
    assert world.refresh(record).verification_status == VerificationStatus.CONFLICTING


def test_the_scan_cannot_supply_a_deadline_the_model_did_not_give(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch)
    [record] = world.records
    reply = world.standard_reply(record)
    reply.update(deadline=None, deadline_kind=None, deadline_evidence=None)
    world.reply_overrides[record.name] = json.dumps(reply)
    _drain(world)
    r = _listed(world, record)
    assert r.deadline is None and _row(world, record).last_reason == "no_deadline"


# -- (k) class and source scope --------------------------------------------------------------------------------------------


def test_every_provider_call_is_backfill_and_attributed_to_the_source(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch)
    records = []

    class Recorder:
        def record(self, usage):
            records.append(usage)

    llm_gate.install_usage_recorder(Recorder())
    _drain(world)
    assert world.gate.classes() == {("generate", "backfill"), ("embed", "backfill")}
    assert records and {u.source_id for u in records} == {world.source.id}


# -- (l) the single page ---------------------------------------------------------------------------------------------------


def test_a_page_without_siblings_behaves_as_before(session, monkeypatch):
    world = World(session, monkeypatch)
    [record] = world.records
    prompts = []
    real = world.reply
    world.reply = lambda prompt: (prompts.append(prompt), real(prompt))[1]
    result = _drain(world)
    assert result.promoted == 1
    assert world.detail_fetches() == [world.page_url(record)] and world.client.generate_calls == 1
    assert prompts[0].startswith(f"Official scholarship page (source: {world.page_url(record)})")
    assert [(p.role, p.outcome) for p in _pages(world, record)] == [("intro", "fetched")]
    r = world.refresh(record)
    assert r.requirements[0].evidence_snippet == GPA_QUOTE and r.requirements[0].evidence_url == world.page_url(record)


def test_a_single_page_with_two_deadline_sentences_is_not_scanned(session, monkeypatch):
    world = World(session, monkeypatch, page_extra="<p>The deadline for referees is 28 February 2027.</p>")
    [record] = world.records
    _drain(world)
    assert world.refresh(record).verification_status == VerificationStatus.VERIFIED  # as in 004: no sibling, no scan


# -- P-19 (2026-12-10 addition): "rolling" or "no deadline" against a page that states a deadline date ----------------------

ROLLING = "Applications are accepted all year round."
NO_DEADLINE = "There is no deadline for this award."
STATED_DATE = "The deadline is 15 January 2027."


def _non_date_reply(world, record, kind, quote):
    reply = world.standard_reply(record)
    reply.update(deadline=None, deadline_kind=kind, deadline_evidence=quote)
    world.reply_overrides[record.name] = json.dumps(reply)


@pytest.mark.parametrize("kind, quote", [("rolling", ROLLING), ("not_applicable", NO_DEADLINE)])
def test_a_non_date_answer_with_a_sibling_deadline_date_is_not_promoted(session, monkeypatch, kind, quote):
    world = PageSetWorld(session, monkeypatch, intro_body=f"<p>{quote}</p>", siblings={
        ELIGIBILITY_FILE: ("Eligibility Criteria", "<p>Eligibility: applicants need a minimum GPA of 3.5.</p>"),
        APPLY_FILE: ("How To Apply", f"<p>{STATED_DATE}</p>"),
    })
    [record] = world.records
    _non_date_reply(world, record, kind, quote)

    result = _drain(world)

    r = world.refresh(record)
    assert result.promoted == 0 and r.verification_status == VerificationStatus.CONFLICTING and r.deadline is None
    field = _field(world, record, "deadline")
    assert field.value_status == "conflicting"
    kept = {v["value"]: (v["evidence_url"], v["evidence_snippet"]) for v in field.value}
    assert set(kept) == {kind, "2027-01-15"}
    assert kept[kind][0] == world.page_url(record) and kept[kind][1].endswith(quote)
    assert kept["2027-01-15"][0] == world.sibling_url(record, APPLY_FILE)
    assert kept["2027-01-15"][1].endswith(STATED_DATE)
    assert _field(world, record, "deadline_state") is None  # the disputed state is not stored as a fact
    assert scholarship_repo.deadline_state(session, r) == "unknown"
    assert _row(world, record).last_reason == "sibling_deadline_conflict"
    assert rc.status_report(session)["sibling_deadline_conflict"] == 1


def test_a_non_date_answer_is_blocked_by_a_past_date_too(session, monkeypatch):
    # there is no extracted date to measure nine months from, so nothing is set apart as an old cycle
    world = PageSetWorld(session, monkeypatch, intro_body=f"<p>{ROLLING}</p>", siblings={
        APPLY_FILE: ("How To Apply", "<p>The deadline was 10 January 2025.</p>"),
        ELIGIBILITY_FILE: ("Eligibility Criteria", "<p>Eligibility: applicants need a minimum GPA of 3.5.</p>"),
    })
    [record] = world.records
    _non_date_reply(world, record, "rolling", ROLLING)
    _drain(world)
    assert world.refresh(record).verification_status == VerificationStatus.CONFLICTING


def test_a_rolling_answer_with_no_sibling_date_is_promoted_as_before(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch, intro_body=f"<p>{ROLLING}</p>")
    del world.siblings[APPLY_FILE]
    world.rebuild_pages()
    [record] = world.records
    _non_date_reply(world, record, "rolling", ROLLING)
    _drain(world)
    r = world.refresh(record)
    assert r.verification_status == VerificationStatus.VERIFIED
    assert scholarship_repo.deadline_state(session, r) == "rolling"


def test_a_single_page_rolling_record_with_a_deadline_sentence_is_unchanged(session, monkeypatch):
    world = World(session, monkeypatch, page_extra=f"<p>{ROLLING}</p>")  # the page also says it closes on 15 January 2027
    [record] = world.records
    _non_date_reply(world, record, "rolling", ROLLING)
    _drain(world)
    r = world.refresh(record)
    assert r.verification_status == VerificationStatus.VERIFIED
    assert scholarship_repo.deadline_state(session, r) == "rolling"


# -- P-19 (2026-12-14): the wording "The application closes on ..." is a deadline phrase -------------------------------------


def test_a_sibling_saying_the_application_closes_on_a_different_date_is_a_conflict(session, monkeypatch):
    sentence = "The application closes on 28 February 2027."
    world = PageSetWorld(session, monkeypatch, intro_body=f"<p>{sentence}</p>")  # How To Apply: 15 January 2027
    [record] = world.records
    result = _drain(world)
    r = world.refresh(record)
    assert result.promoted == 0 and r.verification_status == VerificationStatus.CONFLICTING
    assert _row(world, record).last_reason == "sibling_deadline_conflict"
    kept = {v["value"]: v["evidence_snippet"] for v in _field(world, record, "deadline").value}
    assert set(kept) == {"2027-01-15", "2027-02-28"} and kept["2027-02-28"].endswith(sentence)


def test_the_same_wording_with_the_same_date_is_no_conflict(session, monkeypatch):
    world = PageSetWorld(session, monkeypatch, intro_body="<p>The application closes on 15 January 2027.</p>")
    _drain(world)
    assert world.refresh(world.records[0]).verification_status == VerificationStatus.VERIFIED
