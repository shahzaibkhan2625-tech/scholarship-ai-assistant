"""006 T633 (FR-PAGES-1, FR-PAGES-2, FR-PAGES-5, SC-001, N-6, N-7): the sibling pages of a record's found page.

Against the saved public HEC pages (tests/fixtures/hec/, see its README). Pure: no network, no database, no model."""

from pathlib import Path

import pytest

from app.tools import find_sibling_pages as fsp
from app.tools.find_sibling_pages import find_sibling_pages

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "hec"
HOST = "www.hec.gov.pk"
BASE = "https://www.hec.gov.pk/english/scholarshipsgrants"
LISTING = f"{BASE}/Pages/default.aspx"
PREFIXES = ("/english/scholarshipsgrants/",)


def _html(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _find(program: str, fixture: str, **kw):
    kw.setdefault("cap", 5)
    kw.setdefault("listing_url", LISTING)
    return find_sibling_pages(f"{BASE}/{program}/Pages/default.aspx", _html(fixture), HOST, PREFIXES, **kw)


def _names(pages):
    return [(url.rsplit("/", 1)[1], role) for url, role in pages]


def _reason(rejected, ending: str) -> str:
    [reason] = {r for url, r in rejected if url.endswith(ending)}
    return reason


def test_nbs_yields_the_four_role_pages_in_the_fixed_order():
    pages, rejected = _find("NBS", "nbs_intro.html")
    assert _names(pages) == [
        ("Eligibility-Criteria.aspx", "eligibility"),
        ("How-To-Apply.aspx", "apply"),
        ("Financial-Support.aspx", "funding"),
        ("Downloads.aspx", "documents"),
    ]
    assert all(url.startswith(f"{BASE}/NBS/Pages/") for url, _ in pages)
    for ending in ("Scholarship-Award-Process.aspx", "Freqently-Asked-Question.aspx", "Contact-Us.aspx"):
        assert _reason(rejected, ending) == "other"


def test_the_cap_counts_the_intro_page():
    pages, rejected = _find("NBS", "nbs_intro.html", cap=4)
    assert [role for _, role in pages] == ["eligibility", "apply", "funding"]
    assert _reason(rejected, "Downloads.aspx") == "skipped_cap"


def test_the_fifth_role_candidate_is_skipped_by_the_default_cap():
    html = _html("nbs_intro.html").replace(
        "</body>", '<a href="/english/scholarshipsgrants/NBS/Pages/Application-Forms.aspx">Forms</a></body>'
    )
    result = find_sibling_pages(f"{BASE}/NBS/Pages/default.aspx", html, HOST, PREFIXES, cap=5)
    assert len(result.pages) == 4
    [(url, reason)] = [(u, r) for u, r in result.rejected if r == "skipped_cap"]
    assert url.endswith("/NBS/Pages/Downloads.aspx")  # "Application Forms" is an `apply` page and ranks before `documents`
    assert result.capped == [(url, "documents")]


def test_a_cap_of_one_means_the_intro_only():
    pages, rejected = _find("NBS", "nbs_intro.html", cap=1)
    assert pages == []
    assert sum(1 for _, r in rejected if r == "skipped_cap") == 4


def test_ipfp_takes_the_application_page_by_its_slug():
    pages, _ = _find("IPFP", "ipfp_intro.html")
    assert ("How-to-Apply.aspx", "apply") in _names(pages)
    assert [role for _, role in pages] == ["eligibility", "apply", "funding"]


def test_ipfp_files_are_never_pages():
    pages, rejected = _find("IPFP", "ipfp_intro.html")
    assert not [u for u, _ in pages if u.lower().endswith((".pdf", ".docx", ".png", ".jpeg"))]
    # the IPFP files live outside the `Pages/` directory, so they are refused either way
    assert _reason(rejected, "Consent%20Form.pdf") in {"other_directory", "not_a_page"}


def test_lgsp_takes_criteria_by_slug_and_terms_as_documents():
    pages, rejected = _find("LGSP", "lgsp_intro.html")
    assert _names(pages) == [
        ("Eligibility-Criteria.aspx", "eligibility"),
        ("How-to-Apply.aspx", "apply"),
        ("Financial-Support.aspx", "funding"),
        ("Terms-Conditions.aspx", "documents"),
    ]
    assert _reason(rejected, "PML-LGS.aspx") == "other"


def test_hag_has_benefits_and_criteria_and_no_apply_page():
    pages, _ = _find("HAG", "hag_intro.html")
    assert _names(pages) == [("Criteria.aspx", "eligibility"), ("Benefits.aspx", "funding")]


def test_azs_is_nested_and_its_parent_page_is_a_different_directory():
    pages, rejected = _find("lao/AZS", "azs_intro.html")
    assert _names(pages) == [("Eligibility-Criteria.aspx", "eligibility"), ("How-to-Apply.aspx", "apply")]
    assert all("/lao/AZS/Pages/" in url for url, _ in pages)
    assert _reason(rejected, "/scholarshipsgrants/lao/Pages/default.aspx") == "other_directory"
    assert _reason(rejected, "/scholarshipsgrants/lao/AZS/Pages/default.aspx") == "intro_page"
    assert _reason(rejected, "/scholarshipsgrants/Pages/default.aspx") == "listing_page"


def test_an_intro_that_is_not_default_aspx_still_works():
    intro = f"{BASE}/Pages/FDP.aspx"
    assert "href='/english/scholarshipsgrants/Pages/FDP.aspx'" in _html("fdp_listing_card.html")
    html = (
        '<a href="/english/scholarshipsgrants/Pages/FDP.aspx">Introduction</a>'
        '<a href="/english/scholarshipsgrants/Pages/default.aspx">Scholarships</a>'
        '<a href="Eligibility-Criteria.aspx">Eligibility Criteria</a>'
        '<a href="/english/scholarshipsgrants/NBS/Pages/How-To-Apply.aspx">How To Apply</a>'
    )
    result = find_sibling_pages(intro, html, HOST, PREFIXES, listing_url=LISTING, cap=5)
    assert result.pages == [(f"{BASE}/Pages/Eligibility-Criteria.aspx", "eligibility")]
    assert _reason(result.rejected, "/Pages/default.aspx") == "listing_page"  # same directory as the intro
    assert _reason(result.rejected, "/Pages/FDP.aspx") == "intro_page"
    assert _reason(result.rejected, "/NBS/Pages/How-To-Apply.aspx") == "other_directory"


def test_the_listing_fixture_has_the_37_cards():
    assert _html("hec_listing_cards.html").count("class='read-more-arrow'") == 37


@pytest.mark.parametrize(
    "href, reason",
    [
        ("https://other.example.org/p/x/Eligibility.aspx", "off_domain"),
        ("https://sub.hec.gov.pk/p/x/Eligibility.aspx", "off_domain"),
        ("/q/Eligibility.aspx", "outside_prefix"),
        ("/p/y/Eligibility.aspx", "other_directory"),
        ("/p/x/../y/Eligibility.aspx", "other_directory"),
        ("https://www.hec.gov.pk/p/x/%2e%2e/y/Eligibility.aspx", "other_directory"),
        ("/p/list.aspx", "listing_page"),
        ("/p/x/intro.aspx", "intro_page"),
        ("/p/x/INTRO.aspx", "intro_page"),
        ("/p/x/Eligibility.pdf", "not_a_page"),
        ("/p/x/Eligibility.docx", "not_a_page"),
        ("/p/x/Eligibility.png", "not_a_page"),
        ("javascript:openEligibility()", "not_a_link"),
        ("#eligibility", "not_a_link"),
        ("mailto:eligibility@hec.gov.pk", "not_a_link"),
    ],
)
def test_every_refused_link_has_a_reason_class(href, reason):
    result = find_sibling_pages(
        "https://www.hec.gov.pk/p/x/intro.aspx", f'<a href="{href}">Eligibility</a>', HOST, ("/p/",),
        listing_url="https://www.hec.gov.pk/p/list.aspx", cap=5,
    )
    assert result.pages == []
    assert [r for _, r in result.rejected] == [reason]


@pytest.mark.parametrize("name", ["Eligibility.aspx", "Eligibility.html", "Eligibility.htm", "Eligibility"])
def test_the_page_extensions(name):
    result = find_sibling_pages("https://www.hec.gov.pk/p/x/intro.aspx", f'<a href="{name}">x</a>', HOST, (), cap=5)
    assert result.pages == [(f"https://www.hec.gov.pk/p/x/{name}", "eligibility")]


def test_words_that_only_contain_a_keyword_do_not_give_a_role():
    html = '<a href="Information.aspx">Information</a><a href="Performance.aspx">Performance</a>'
    result = find_sibling_pages("https://www.hec.gov.pk/p/x/intro.aspx", html, HOST, (), cap=5)
    assert result.pages == []


def test_document_order_breaks_ties_within_a_role_and_repeats_count_once():
    html = (
        '<a href="b-criteria.aspx">Criteria</a><a href="a-criteria.aspx">Criteria</a>'
        '<a href="b-criteria.aspx#top">Criteria</a>'
    )
    result = find_sibling_pages("https://www.hec.gov.pk/p/x/intro.aspx", html, HOST, (), cap=5)
    assert [u.rsplit("/", 1)[1] for u, _ in result.pages] == ["b-criteria.aspx", "a-criteria.aspx"]


def test_the_result_is_deterministic():
    first = _find("NBS", "nbs_intro.html")
    for _ in range(3):
        again = _find("NBS", "nbs_intro.html")
        assert (again.pages, again.rejected) == (first.pages, first.rejected)


def test_www_and_non_www_are_one_host():
    html = '<a href="https://hec.gov.pk/p/x/Eligibility.aspx">Eligibility</a>'
    result = find_sibling_pages("https://www.hec.gov.pk/p/x/intro.aspx", html, HOST, ("/p/",), cap=5)
    assert [role for _, role in result.pages] == ["eligibility"]


def test_an_approved_additional_host_is_accepted_and_an_unlisted_one_is_not():
    html = (
        '<a href="https://apply.example.org/portal/How-to-Apply.aspx">How to Apply</a>'
        '<a href="https://apply.example.org/elsewhere/Eligibility.aspx">Eligibility</a>'
        '<a href="https://unlisted.example.net/portal/Eligibility.aspx">Eligibility</a>'
    )
    result = find_sibling_pages(
        "https://www.hec.gov.pk/p/x/intro.aspx", html, HOST, ("/p/",), extra_hosts=(("apply.example.org", "/portal/"),), cap=5
    )
    assert result.pages == [("https://apply.example.org/portal/How-to-Apply.aspx", "apply")]
    assert [r for _, r in result.rejected] == ["off_domain", "off_domain"]


def test_the_default_cap_is_the_setting(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "confirm_max_pages", 2)
    result = find_sibling_pages(f"{BASE}/NBS/Pages/default.aspx", _html("nbs_intro.html"), HOST, PREFIXES)
    assert [role for _, role in result.pages] == ["eligibility"]


def test_the_module_uses_no_network_and_no_model():
    source = Path(fsp.__file__).read_text(encoding="utf-8")
    for forbidden in ("httpx", "web_fetch", "app.core.llm", "sqlalchemy"):
        assert forbidden not in source, forbidden


def test_refused_links_that_would_have_had_a_role_are_listed_for_the_record():
    html = (
        '<a href="https://other.example.org/Eligibility.aspx">Eligibility</a>'
        '<a href="/q/How-To-Apply.aspx">How To Apply</a>'
        '<a href="https://social.example.org/share">Share</a>'
        '<a href="/p/y/Eligibility.aspx">Eligibility</a>'  # another programme's page: not this record's business
    )
    result = find_sibling_pages("https://www.hec.gov.pk/p/x/intro.aspx", html, HOST, ("/p/",), cap=5)
    assert result.excluded == [
        ("https://other.example.org/Eligibility.aspx", "eligibility"),
        ("https://www.hec.gov.pk/q/How-To-Apply.aspx", "apply"),
    ]
