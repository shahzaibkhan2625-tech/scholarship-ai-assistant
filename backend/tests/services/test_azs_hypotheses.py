"""006 T657 (FR-FACT-1, SC-002): what grounding does TODAY with each hypothesis for the AZS miss (research R-2).

The saved AZS page, a fake provider reply per hypothesis, the real extraction parsing and the real grounding. Which
hypothesis is true is decided by the owner's one-off `probe` run (T660), not here; a later fix changes only the
hypothesis it confirms. The paraphrase and one-word guards must keep passing after every fix."""

import json
from pathlib import Path

import pytest

from app.core import llm
from app.core.llm_gate import Priority, llm_priority
from app.core import llm_gate
from app.rag.loaders import load_html
from app.services.fact_grounding import ground_facts, quote_is_grounded
from app.tools.extract_requirements import extract_requirements_from_page

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "hec"
URL = "https://www.hec.gov.pk/english/scholarshipsgrants/lao/AZS/Pages/default.aspx"
PAGE = load_html((FIXTURES / "azs_intro.html").read_text(encoding="utf-8"), source_url=URL, scholarship_id="").text
QUOTA = "providing three (3) scholarship slots for Pakistan/AJ&K national in bachelor, master and doctoral"


class _Gate:
    def acquire(self, request_type, priority):
        pass

    def report_provider_error(self, request_type, error):
        pass


@pytest.fixture
def ground(monkeypatch):
    llm_gate.install_gate(_Gate())

    def run(requirements):
        reply = json.dumps({"name": "Azerbaijan Government Scholarships", "requirements": requirements})

        class Provider:
            models = None

            def generate_content(self, **kw):
                return type("R", (), {"text": reply})()

        provider = Provider()
        provider.models = provider
        monkeypatch.setattr(llm, "get_gemini_client", lambda: provider)
        with llm_priority(Priority.BACKFILL):
            extracted = extract_requirements_from_page(PAGE, source_url=URL)
        return ground_facts(PAGE, extracted)

    yield run
    llm_gate.install_gate(None)


def _requirement(value="Pakistan/AJ&K", category="nationality", quote=QUOTA):
    return {"category": category, "key": "nationality", "value": value, "evidence": quote}


def test_the_saved_page_holds_the_sentence_of_research_r2():
    assert QUOTA in PAGE and "Deadline for applications on HEC scholarship portal is: 20 March 2026" in PAGE


def test_control_the_faithful_quote_with_the_value_as_written_grounds(ground):
    page = ground([_requirement()])
    assert page.requirements[0].grounded and page.eligibility_grounded_count == 1


@pytest.mark.parametrize("value", ["Pakistani", ["Pakistan", "Azad Jammu and Kashmir"]])
def test_h1_a_value_that_is_not_written_in_the_quote_is_ungrounded_today(ground, value):
    page = ground([_requirement(value=value)])
    assert quote_is_grounded(QUOTA, PAGE)  # the quote is fine: only the value fails
    assert not page.requirements[0].grounded and page.eligibility_grounded_count == 0


def test_h2_the_quota_sentence_as_other_is_stored_but_not_counted_as_eligibility(ground):
    page = ground([_requirement(category="other")])
    assert page.requirements[0].grounded and page.eligibility_grounded_count == 0


def test_h3_no_requirement_means_no_eligibility(ground):
    assert ground([]).eligibility_grounded_count == 0


@pytest.mark.parametrize(
    "quote",
    [
        'under " Heydar Aliyev – International Educational Grant Program 2026/27"',  # straight quote for the curly one
        "under “Heydar Aliyev – International Educational Grant Program 2026/27”",  # "cleaned" curly quotes
        QUOTA.replace("scholarship slots", "scholarship​ slots"),  # a zero-width space added
        "(4:00 pm Pakistan Standard Time) Page",  # the page's zero-width space stripped
        QUOTA.replace("AJ&K", "AJ&amp;K"),
        QUOTA.replace("AJ&K", "AJ & K"),
    ],
    ids=["straight-quote", "curly-quotes", "zero-width-added", "zero-width-stripped", "html-entity", "spaced-ampersand"],
)
def test_h4_a_quote_with_changed_characters_is_ungrounded_today(ground, quote):
    value = "Pakistan" if "Pakistan" in quote else "Heydar"
    assert not ground([_requirement(value=value, quote=quote)]).requirements[0].grounded


def test_guard_a_paraphrase_stays_ungrounded(ground):
    paraphrase = "three scholarships are offered to nationals of Pakistan and AJ&K for bachelor, master and doctoral study"
    assert not ground([_requirement(value="Pakistan", quote=paraphrase)]).requirements[0].grounded


def test_guard_one_changed_word_stays_ungrounded(ground):
    assert not ground([_requirement(quote=QUOTA.replace("three (3)", "five (3)"))]).requirements[0].grounded
