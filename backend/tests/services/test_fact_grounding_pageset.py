"""006 T644 (FR-PAGES-4, FR-PAGES-5, SC-001, SC-002): grounding over a page set, one page at a time.

Also the deterministic deadline-phrase scan of plan P-19 (deviation N-12): it never supplies a date, it only reports
the dates that disagree with the extracted one. Pure: no database, no network, no model."""

from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from app.rag.loaders import load_html
from app.services.fact_grounding import ground_facts, ground_facts_for_set, qualification, scan_sibling_deadlines
from app.tools.extract_requirements import ExtractedFundingDetails, ExtractedRequirement, ExtractedScholarshipData, SetPage

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "hec"
INTRO = "The fund supports students. The application closes on 15 January 2027."
ELIGIBILITY = "Eligibility: applicants must hold a Bachelor degree with a minimum GPA of 3.5."
FUNDING = "The award covers tuition in full."
CLOSED = "Applications for this call are now closed."
MODEL_DATE = date(2027, 1, 15)
TODAY = date(2026, 12, 10)


def _pages(*texts):
    roles = ("intro", "eligibility", "funding", "apply", "documents")
    return [SetPage(url=f"https://a.example.test/p/{n}", role=roles[n], text=t) for n, t in enumerate(texts)]


def _data(**kw):
    kw.setdefault("name", "Fund")
    kw.setdefault("requirements", [ExtractedRequirement(category="gpa", key="min_gpa", value=3.5, evidence="minimum GPA of 3.5")])
    kw.setdefault("deadline", "2027-01-15")
    kw.setdefault("deadline_kind", "date")
    kw.setdefault("deadline_evidence", "The application closes on 15 January 2027.")
    return ExtractedScholarshipData(**kw)


def _text(name):
    return load_html((FIXTURES / name).read_text(encoding="utf-8"), source_url="", scholarship_id="").text


def test_a_quote_found_only_on_page_two_grounds_and_names_page_two():
    pages = _pages(INTRO, ELIGIBILITY)
    grounded = ground_facts_for_set(pages, _data())
    [requirement] = grounded.requirements
    assert requirement.grounded and requirement.evidence_url == pages[1].url
    assert grounded.deadline == MODEL_DATE and grounded.deadline_evidence_url == pages[0].url
    assert grounded.eligibility_grounded_count == 1 and qualification(grounded) is None


def test_each_fact_carries_its_own_page():
    pages = _pages(CLOSED, ELIGIBILITY, FUNDING, INTRO)
    data = _data(
        closing_evidence=CLOSED,
        funding_details=ExtractedFundingDetails(tuition_coverage="in full", evidence=FUNDING),
    )
    grounded = ground_facts_for_set(pages, data)
    assert grounded.closing_evidence_url == pages[0].url
    assert grounded.requirements[0].evidence_url == pages[1].url
    assert grounded.funding.evidence_url == pages[2].url
    assert grounded.deadline_evidence_url == pages[3].url


@pytest.mark.parametrize(
    "quote",
    [
        "The fund supports students. Eligibility: applicants must hold a Bachelor degree",  # spans two pages
        "=== PAGE 2 (eligibility) https://a.example.test/p/1 === Eligibility",  # spans the page marker
    ],
)
def test_a_quote_that_spans_pages_or_the_marker_does_not_ground(quote):
    pages = _pages("The fund supports students.", "Eligibility: applicants must hold a Bachelor degree.")
    data = _data(requirements=[ExtractedRequirement(category="eligibility", key="degree", value="Bachelor", evidence=quote)])
    [requirement] = ground_facts_for_set(pages, data).requirements
    assert not requirement.grounded and requirement.evidence_url is None and requirement.snippet is None


def test_a_quote_on_two_pages_takes_the_first_in_position_order():
    pages = _pages("Nothing here.", ELIGIBILITY, ELIGIBILITY)
    assert ground_facts_for_set(pages, _data()).requirements[0].evidence_url == pages[1].url


def test_eligibility_counts_as_it_does_for_one_page():
    data = _data(requirements=[
        ExtractedRequirement(category="gpa", key="min_gpa", value=3.5, evidence="minimum GPA of 3.5"),
        ExtractedRequirement(category="other", key="note", value="Bachelor", evidence="a Bachelor degree"),
    ])
    assert ground_facts_for_set(_pages(INTRO, ELIGIBILITY), data).eligibility_grounded_count == 1


def test_a_paraphrase_fails_on_every_page():
    data = _data(requirements=[ExtractedRequirement(category="gpa", key="min_gpa", value=3.5, evidence="a GPA of at least 3.5")])
    grounded = ground_facts_for_set(_pages(INTRO, ELIGIBILITY), data)
    assert grounded.eligibility_grounded_count == 0 and qualification(grounded) == "no_eligibility"


def test_a_page_over_the_limit_marks_the_set_truncated():
    grounded = ground_facts_for_set(_pages(INTRO, ELIGIBILITY + " x" * 600), _data(), max_input_chars=1000)
    assert grounded.truncated and qualification(grounded) == "page_truncated"


def _without_urls(grounded):
    return replace(
        grounded,
        requirements=[replace(r, evidence_url=None) for r in grounded.requirements],
        funding=None if grounded.funding is None else replace(grounded.funding, evidence_url=None),
        deadline_evidence_url=None,
        closing_evidence_url=None,
    )


@pytest.mark.parametrize(
    "text, data",
    [
        (f"{INTRO} {ELIGIBILITY}", _data()),
        (f"{INTRO} {ELIGIBILITY} {FUNDING} {CLOSED}",
         _data(closing_evidence=CLOSED, country="Pakistan",
               funding_details=ExtractedFundingDetails(tuition_coverage="in full", evidence=FUNDING))),
        ("Nothing relevant.", _data()),
        (f"{ELIGIBILITY} Applications are accepted all year.",
         _data(deadline=None, deadline_kind="rolling", deadline_evidence="Applications are accepted all year.")),
    ],
)
def test_a_one_page_set_equals_ground_facts_field_for_field(text, data):
    [page] = _pages(text)
    single, as_set = ground_facts(text, data), ground_facts_for_set([page], data)
    assert _without_urls(as_set) == single  # every field but the new page reference (N-12 default 4)
    for requirement in as_set.requirements:
        assert requirement.evidence_url == (page.url if requirement.grounded else None)
    assert as_set.deadline_evidence_url == (page.url if single.deadline_kind else None)
    assert as_set.closing_evidence_url == (page.url if single.closing_snippet else None)
    if single.funding:
        assert as_set.funding.evidence_url == page.url


# -- P-19: the deadline-phrase scan ----------------------------------------------------------------------------------------


def _scan(*texts, model=MODEL_DATE, today=TODAY):
    return scan_sibling_deadlines(_pages(*texts), model, today=today)


@pytest.mark.parametrize(
    "sentence",
    [
        "The deadline is 15 January 2027.",
        "The last date to submit is January 15, 2027.",
        "Closing date: 2027-01-15.",
        "Please apply by 15th January, 2027.",
        "Applications close on 15 Jan. 2027.",
    ],
)
def test_ladder_step_1_the_same_date_in_any_format_is_no_conflict(sentence):
    scan = _scan(INTRO, sentence)
    assert scan.conflicts == [] and scan.old_cycle == []


@pytest.mark.parametrize(
    "text",
    [
        "Applicants must be below 35 years on or before 15th September 2027.",
        "The test score must be obtained on or after March 20, 2025.",
        "Classes begin on 1 September 2027. The deadline will be announced.",
        "No dates at all.",
    ],
)
def test_ladder_step_1_a_date_outside_a_deadline_sentence_is_not_read(text):
    scan = _scan(INTRO, text)
    assert scan.conflicts == [] and scan.old_cycle == []


def test_ladder_step_2_a_past_date_nine_months_or_more_earlier_is_an_old_cycle():
    scan = _scan(INTRO, "The deadline was 20 January 2026.")
    assert scan.conflicts == []
    [old] = scan.old_cycle
    assert old.deadline == date(2026, 1, 20) and old.url == "https://a.example.test/p/1"


def test_ladder_step_2_exactly_nine_months_earlier_and_past_is_an_old_cycle():
    scan = _scan(INTRO, "The deadline was 15 April 2026.")
    assert [o.deadline for o in scan.old_cycle] == [date(2026, 4, 15)] and scan.conflicts == []


def test_the_boundary_a_past_date_just_under_nine_months_earlier_is_a_conflict():
    scan = _scan(INTRO, "The deadline was 16 April 2026.")
    assert [c.deadline for c in scan.conflicts] == [date(2026, 4, 16)] and scan.old_cycle == []


def test_nine_months_before_the_model_date_but_not_yet_past_is_a_conflict():
    scan = _scan("The fund supports students.", "The deadline is 1 January 2027.", model=date(2027, 12, 31), today=TODAY)
    assert [c.deadline for c in scan.conflicts] == [date(2027, 1, 1)] and scan.old_cycle == []


@pytest.mark.parametrize("sentence", ["The deadline is 28 February 2027.", "The deadline is 1 January 2027."])
def test_ladder_step_3_any_other_date_is_a_conflict_whether_later_or_earlier(sentence):
    scan = _scan(INTRO, sentence)
    [conflict] = scan.conflicts
    assert conflict.url == "https://a.example.test/p/1" and conflict.quote == sentence


def test_the_scan_keeps_one_entry_per_different_date_with_its_first_page():
    scan = _scan("The deadline is 1 March 2027.", "Closing date 1 March 2027.", "Apply by 2 March 2027.")
    assert [(c.deadline, c.url[-1]) for c in scan.conflicts] == [(date(2027, 3, 1), "0"), (date(2027, 3, 2), "2")]


@pytest.mark.parametrize(
    "sentence",
    ["The deadline is 5 p.m. on 1 March 2027.", "The deadline is 1 Mar. 2027.", "Last date: 4 p.m. 1 March 2027."],
)
def test_an_abbreviation_does_not_cut_the_date_off_its_sentence(sentence):
    assert [c.deadline for c in _scan(INTRO, sentence).conflicts] == [date(2027, 3, 1)]


def test_the_real_azs_pages_agree_on_their_deadline():
    pages = _pages(_text("azs_intro.html"), _text("azs_eligibility.html"), _text("azs_how_to_apply.html"))
    scan = scan_sibling_deadlines(pages, date(2026, 3, 20), today=TODAY)
    assert scan.conflicts == [] and scan.old_cycle == []  # the age and test-score dates are not deadline sentences


def test_the_kept_quote_always_shows_the_date_even_after_a_long_unpunctuated_preamble():
    menu = "Home Scholarships Contact " * 30  # page text is flattened: a menu runs into the first sentence
    [conflict] = _scan(INTRO, f"{menu}The deadline is 28 February 2027.").conflicts
    assert "The deadline is 28 February 2027." in conflict.quote and len(conflict.quote) <= 300
    assert conflict.quote.removesuffix("...") in f"{menu}The deadline is 28 February 2027."  # verbatim


def test_without_an_extracted_date_every_stated_deadline_date_is_a_conflict():
    scan = _scan("Applications are accepted all year.", "The deadline is 1 March 2027. The last date was 1 March 2020.", model=None)
    assert [c.deadline for c in scan.conflicts] == [date(2027, 3, 1), date(2020, 3, 1)] and scan.old_cycle == []


@pytest.mark.parametrize("sentence", ["The application closes on 28 February 2027.", "The applications close on 28 February 2027."])
def test_the_application_closes_wording_is_a_deadline_phrase(sentence):
    assert [c.deadline for c in _scan(INTRO, sentence).conflicts] == [date(2027, 2, 28)]
