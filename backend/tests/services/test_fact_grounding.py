"""004 T520 (FR-VERIFY-1, FR-VERIFY-9, research R-06; audit T-07, P4-EL-1, P4-EL-3): deterministic fact grounding.

A fact becomes `known` only when its evidence quote is found verbatim (case and whitespace aside) in the fetched page
text, passes the existing `ground_check` at threshold 1.0, AND the fact's value occurs inside the quote. The model's own
`confidence` and `value_status` are ignored. Pure functions: no database, no network, no provider."""

from datetime import date

import pytest

from app.services.fact_grounding import SNIPPET_MAX, ground_facts, parse_dates
from app.tools.extract_requirements import ExtractedFundingDetails, ExtractedRequirement, ExtractedScholarshipData

PAGE = (
    "Test Scholarship for International Students. Eligibility: applicants must hold a Bachelor degree with a minimum "
    "GPA of 3.5 out of 4.0. Applicants must be citizens of Pakistan. An official transcript is required. "
    "The application closes on 15 January 2027. The scholarship covers tuition fees in full and a monthly stipend. "
    "Language: IELTS 6.5 or equivalent."
)


def _req(key="min_gpa", value=3.5, evidence="minimum GPA of 3.5", category="gpa", **kw):
    return ExtractedRequirement(category=category, key=key, value=value, evidence=evidence, **kw)


def _data(requirements=(), **kw):
    return ExtractedScholarshipData(name="Test Scholarship", requirements=list(requirements), **kw)


# -- requirements ---------------------------------------------------------------------------------------------------------


def test_a_requirement_with_a_quote_found_on_the_page_and_its_value_in_the_quote_is_known_and_verified():
    page = ground_facts(PAGE, _data([_req()]))
    [req] = page.requirements
    assert req.grounded and req.value_status == "known" and req.confidence == "verified"
    assert req.snippet == "minimum GPA of 3.5"
    assert page.eligibility_grounded_count == 1


def test_the_models_own_labels_are_ignored_in_both_directions():
    liar = _req(evidence="minimum GPA of 9.9", value=9.9, value_status="known", confidence="verified")  # not on the page
    honest = _req(key="nationality", category="nationality", value="Pakistan", evidence="citizens of Pakistan",
                  value_status="unknown", confidence="unknown")
    page = ground_facts(PAGE, _data([liar, honest]))
    liar_out, honest_out = page.requirements
    assert not liar_out.grounded and liar_out.value_status == "unknown" and liar_out.confidence == "inferred"
    assert liar_out.snippet is None
    assert honest_out.grounded and honest_out.value_status == "known" and honest_out.confidence == "verified"
    assert page.eligibility_grounded_count == 1


def test_a_qualifier_the_model_attached_to_a_grounded_requirement_is_kept_but_never_counts_as_eligibility():
    conditional = _req(key="language", category="language", value="IELTS 6.5", evidence="IELTS 6.5 or equivalent", value_status="conditional")
    page = ground_facts(PAGE, _data([conditional]))
    [req] = page.requirements
    assert req.grounded and req.value_status == "conditional" and req.confidence == "verified"
    assert page.eligibility_grounded_count == 0  # only `known` requirements count (ADR-0017 decision 4)


def test_a_quote_on_the_page_whose_value_is_not_in_the_quote_is_not_grounded():
    page = ground_facts(PAGE, _data([_req(value=4.0, evidence="minimum GPA of 3.5")]))
    assert not page.requirements[0].grounded


def test_no_quote_means_unknown():
    page = ground_facts(PAGE, _data([_req(evidence=None), _req(evidence="   ")]))
    assert [r.value_status for r in page.requirements] == ["unknown", "unknown"]
    assert [r.snippet for r in page.requirements] == [None, None]
    assert page.eligibility_grounded_count == 0


def test_a_quote_is_matched_ignoring_case_and_whitespace_but_nothing_else():
    ok = ground_facts(PAGE, _data([_req(evidence="MINIMUM   gpa  of 3.5")]))
    assert ok.requirements[0].grounded
    assert ok.requirements[0].snippet == "MINIMUM   gpa  of 3.5"  # the model's quote as given, never composed
    bad = ground_facts(PAGE, _data([_req(evidence="a minimum GPA of exactly 3.5 points")]))
    assert not bad.requirements[0].grounded


def test_a_float_value_is_found_in_a_quote_that_writes_it_as_an_integer():
    page = ground_facts("Applicants need at least 3 years of experience.", _data([
        _req(key="experience_years", category="experience", value=3.0, evidence="at least 3 years of experience")
    ]))
    assert page.requirements[0].grounded


def test_a_requirement_without_a_value_is_grounded_by_its_key_words_in_the_quote():
    present = ground_facts(PAGE, _data([_req(key="transcript", category="academic", value=None, evidence="An official transcript is required")]))
    assert present.requirements[0].grounded
    absent = ground_facts(PAGE, _data([_req(key="passport_copy", category="other", value=None, evidence="An official transcript is required")]))
    assert not absent.requirements[0].grounded


def test_a_long_quote_is_trimmed_to_300_characters_with_an_ellipsis():
    long_quote = "The selection committee reviews every application " + "in careful detail and " * 20 + "before deciding."
    assert len(long_quote) > SNIPPET_MAX
    page = ground_facts(long_quote, _data([_req(key="selection", category="other", value=None, evidence=long_quote)]))
    [req] = page.requirements
    assert req.grounded
    assert len(req.snippet) <= SNIPPET_MAX and req.snippet.endswith("...")
    assert long_quote.startswith(req.snippet[:-3])  # a verbatim prefix


def test_eligibility_counts_only_grounded_known_requirements_outside_the_other_category():
    data = _data([
        _req(),  # gpa, grounded
        _req(key="nationality", category="nationality", value="Pakistan", evidence="citizens of Pakistan"),  # grounded
        _req(key="language", category="language", value="IELTS 6.5", evidence="IELTS 6.5 or equivalent"),  # grounded
        _req(key="transcript", category="other", value=None, evidence="An official transcript is required"),  # other
        _req(key="age", category="age", value=30, evidence="maximum age of 30"),  # not on the page
    ])
    page = ground_facts(PAGE, data)
    assert [r.grounded for r in page.requirements] == [True, True, True, True, False]
    assert page.eligibility_grounded_count == 3


def test_a_list_value_is_grounded_when_every_item_is_in_the_quote():
    text = "Open to citizens of Pakistan and Bangladesh only."
    both = ground_facts(text, _data([_req(key="eligible_nationalities", category="nationality", value=["Pakistan", "Bangladesh"], evidence="citizens of Pakistan and Bangladesh")]))
    assert both.requirements[0].grounded
    partial = ground_facts(text, _data([_req(key="eligible_nationalities", category="nationality", value=["Pakistan", "Nepal"], evidence="citizens of Pakistan and Bangladesh")]))
    assert not partial.requirements[0].grounded
    empty = ground_facts(text, _data([_req(key="eligible_nationalities", category="nationality", value=[], evidence="citizens of Pakistan and Bangladesh")]))
    assert not empty.requirements[0].grounded


# -- dates ----------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Deadline: 2027-01-15", [date(2027, 1, 15)]),
        ("Deadline: 2027-01-15T23:59:00Z", [date(2027, 1, 15)]),  # a datetime: the first 10 characters (audit P4-LD-2)
        ("closes on 15 January 2027", [date(2027, 1, 15)]),
        ("closes on 15th January 2027", [date(2027, 1, 15)]),
        ("closes on January 15, 2027", [date(2027, 1, 15)]),
        ("closes on Jan 15 2027", [date(2027, 1, 15)]),
        ("closes on 1 March 2027 and 15 March 2027", [date(2027, 3, 1), date(2027, 3, 15)]),
        ("closes on 15/01/2027", []),  # D/M/YYYY is ambiguous between day-first and month-first: rejected
        ("closes on 01/02/2027", []),
        ("closes on 15.01.2027", []),
        ("closes on 31 February 2027", []),  # not a date
        ("closes in January", []),
        ("", []),
    ],
)
def test_parse_dates(text, expected):
    assert parse_dates(text) == expected


def test_a_date_is_accepted_when_the_quote_is_on_the_page_and_contains_the_models_date():
    page = ground_facts(PAGE, _data(deadline="2027-01-15", deadline_kind="date", deadline_evidence="closes on 15 January 2027"))
    assert page.deadline_kind == "date" and page.deadline == date(2027, 1, 15)
    assert page.deadline_snippet == "closes on 15 January 2027"


def test_the_models_datetime_shaped_date_is_accepted_by_its_first_ten_characters():
    page = ground_facts(PAGE, _data(deadline="2027-01-15T00:00:00Z", deadline_kind="date", deadline_evidence="closes on 15 January 2027"))
    assert page.deadline == date(2027, 1, 15)


@pytest.mark.parametrize(
    ("deadline", "evidence"),
    [
        ("2027-02-15", "closes on 15 January 2027"),  # the quote contains a different date
        ("2027-01-15", "closes on 20 February 2027"),  # not on the page
        ("2027-01-15", None),  # no quote
        ("2027-01-15", "closes on 15/01/2027"),  # ambiguous numeric form, even if (here) not on the page
        ("not a date", "closes on 15 January 2027"),
    ],
)
def test_a_date_that_is_not_grounded_leaves_the_deadline_unknown(deadline, evidence):
    page = ground_facts(PAGE, _data(deadline=deadline, deadline_kind="date", deadline_evidence=evidence))
    assert page.deadline is None and page.deadline_kind is None and page.deadline_snippet is None


def test_a_numeric_slash_date_on_the_page_is_never_accepted():
    text = "The application closes on 15/01/2027 for all applicants."
    page = ground_facts(text, _data(deadline="2027-01-15", deadline_kind="date", deadline_evidence="closes on 15/01/2027"))
    assert page.deadline is None


def test_a_date_without_a_stated_kind_is_still_checked_as_a_date():
    page = ground_facts(PAGE, _data(deadline="2027-01-15", deadline_evidence="closes on 15 January 2027"))
    assert page.deadline_kind == "date" and page.deadline == date(2027, 1, 15)


@pytest.mark.parametrize("kind", ["rolling", "not_applicable"])
def test_a_non_date_deadline_needs_its_own_grounded_sentence(kind):
    page_text = "Applications are accepted all year round. There is no fixed closing date."
    ok = ground_facts(page_text, _data(deadline_kind=kind, deadline_evidence="Applications are accepted all year round"))
    assert ok.deadline_kind == kind and ok.deadline is None
    assert ok.deadline_snippet == "Applications are accepted all year round"
    for evidence in (None, "", "Applications are accepted until the funds run out"):
        bad = ground_facts(page_text, _data(deadline_kind=kind, deadline_evidence=evidence))
        assert bad.deadline_kind is None and bad.deadline_snippet is None


def test_an_unknown_deadline_kind_is_not_accepted():
    page = ground_facts(PAGE, _data(deadline_kind="soon", deadline_evidence="closes on 15 January 2027"))
    assert page.deadline_kind is None


# -- funding and closing --------------------------------------------------------------------------------------------------


def test_funding_is_returned_only_when_its_quote_is_grounded():
    funding = ExtractedFundingDetails(tuition_coverage="full", stipend="monthly", evidence="covers tuition fees in full and a monthly stipend",
                                      value_status="known", confidence="verified")
    page = ground_facts(PAGE, _data(funding_details=funding))
    assert page.funding is not None and page.funding.snippet == "covers tuition fees in full and a monthly stipend"
    assert page.funding.fields["tuition_coverage"] == "full"
    bad = ground_facts(PAGE, _data(funding_details=funding.model_copy(update={"evidence": "covers flights and housing"})))
    assert bad.funding is None
    none = ground_facts(PAGE, _data(funding_details=funding.model_copy(update={"evidence": None})))
    assert none.funding is None


def test_a_closing_signal_is_kept_only_when_its_quote_is_grounded():
    text = PAGE + " Applications are now closed."
    assert ground_facts(text, _data(closing_evidence="Applications are now closed")).closing_snippet == "Applications are now closed"
    assert ground_facts(PAGE, _data(closing_evidence="Applications are now closed")).closing_snippet is None
    assert ground_facts(PAGE, _data()).closing_snippet is None


# -- truncation -----------------------------------------------------------------------------------------------------------


def test_a_page_longer_than_the_model_input_limit_is_truncated():
    assert ground_facts("x" * 101, _data(), max_input_chars=100).truncated is True
    assert ground_facts("x" * 100, _data(), max_input_chars=100).truncated is False
    assert ground_facts("x" * 20001, _data()).truncated is True  # default: settings.confirm_model_input_chars
    assert ground_facts("x" * 20000, _data()).truncated is False


def test_grounding_is_deterministic():
    data = _data([_req()], deadline="2027-01-15", deadline_kind="date", deadline_evidence="closes on 15 January 2027")
    assert ground_facts(PAGE, data) == ground_facts(PAGE, data)
