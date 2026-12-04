"""004 T524 (FR-VERIFY-3, FR-VERIFY-1, research R-05; audit P4-EL-2, V-02): finding a record's OWN official page.

A pure function over the listing HTML: no fetch, no model, no database. An anchor, or its enclosing card (at most three
levels up), whose text contains the record's stored name verbatim (case and whitespace aside) is a candidate. The URL must
be on the source's registered host (after the shared `www.` normalisation), inside `allowed_path_prefixes` when set, and
different from the listing URL. Exactly one distinct accepted URL is "found"; anything else is a reason class and nothing
is ever guessed.

Fixtures: the committed trimmed HEC listing (cards whose anchor text is empty: the name is in the card) and a small
hand-built EACEA-shaped catalogue (`tests/fixtures/eacea/listing.html`)."""

import re
from pathlib import Path
from urllib.parse import urljoin, urlparse

import pytest
from bs4 import BeautifulSoup

from app.tools.find_detail_link import (
    AMBIGUOUS_LINK,
    NO_DETAIL_LINK,
    OFF_DOMAIN_LINK,
    OUTSIDE_PREFIX,
    DetailLinkResult,
    find_detail_link,
    find_detail_links,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
HEC_HTML = (FIXTURES / "hec" / "listing.html").read_text(encoding="utf-8")
HEC_LISTING = "https://www.hec.gov.pk/english/scholarshipsgrants/Pages/default.aspx"
HEC_PREFIXES = ("/english/scholarshipsgrants/",)
EACEA_HTML = (FIXTURES / "eacea" / "listing.html").read_text(encoding="utf-8")
EACEA_LISTING = "https://www.eacea.ec.europa.eu/scholarships/emjmd-catalogue_en"
EACEA_PREFIXES = ("/scholarships/emjmd-catalogue_en",)
EACEA_NAMES = [f"{n} Joint Master Programme" for n in ("Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta")]


def _eacea(name):
    return find_detail_links(
        EACEA_HTML, listing_url=EACEA_LISTING, source_domain="www.eacea.ec.europa.eu", names=EACEA_NAMES,
        allowed_path_prefixes=EACEA_PREFIXES,
    )[name]


# -- HEC: the name is in the card, the anchor text is empty ----------------------------------------------------------------


def _hec_cards():
    soup = BeautifulSoup(HEC_HTML, "html.parser")
    cards = []
    for card in soup.select("li.card"):
        name = card["data-position"].strip()
        anchors = {urljoin(HEC_LISTING, a["href"]) for a in card.select("a[href]")}
        cards.append((name, anchors, " ".join(card.get_text(" ").split()).lower()))
    return cards


def test_hec_every_card_with_a_unique_name_resolves_to_exactly_its_own_page():
    cards = _hec_cards()
    names = [name for name, _, _ in cards]
    assert len(names) >= 20
    results = find_detail_links(
        HEC_HTML, listing_url=HEC_LISTING, source_domain="www.hec.gov.pk", names=names, allowed_path_prefixes=HEC_PREFIXES
    )
    found = ambiguous = unresolved = 0
    for name, anchors, text in cards:
        if names.count(name) != 1 or len(anchors) != 1:
            continue
        [expected] = anchors
        result = results[name]
        # a name that another card repeats (HEC prints the category "Learning Opportunities Abroad" on other cards,
        # and one record is named exactly that) is genuinely ambiguous: nothing is picked
        repeated_elsewhere = any(name.lower() in text for n, _, text in cards if n != name)
        holds_another_name = any(
            n != name and re.search(rf"(?<![a-z0-9]){re.escape(n.lower())}(?![a-z0-9])", text) for n in names
        )
        if repeated_elsewhere:
            assert result == DetailLinkResult(url=None, reason=AMBIGUOUS_LINK), name
            ambiguous += 1
        elif holds_another_name:
            # the card prints another record's name (the category tag): it is not told apart from a wide container, so
            # nothing is picked and the record stays `listed` (safe, never a guess)
            assert result == DetailLinkResult(url=None, reason=NO_DETAIL_LINK), name
            unresolved += 1
        elif urlparse(expected).hostname == "www.hec.gov.pk" and urlparse(expected).path.startswith(HEC_PREFIXES[0]):
            assert result.url == expected and result.reason is None, name
            found += 1
        else:
            assert result.url is None and result.reason in {OFF_DOMAIN_LINK, OUTSIDE_PREFIX}, name
    assert found >= 20
    assert ambiguous >= 1  # the fixture really contains the repeated category name
    assert found + ambiguous + unresolved >= 22


def test_hec_a_card_never_matches_a_neighbours_anchor():
    cards = _hec_cards()
    first_name = cards[0][0]
    result = find_detail_link(
        HEC_HTML, listing_url=HEC_LISTING, source_domain="www.hec.gov.pk", name=first_name,
        allowed_path_prefixes=HEC_PREFIXES, other_names=[n for n, _, _ in cards[1:]],
    )
    assert result.url == "https://www.hec.gov.pk/english/scholarshipsgrants/Pages/FDP.aspx"


def test_a_name_that_is_not_on_the_page_is_not_found():
    result = find_detail_link(
        HEC_HTML, listing_url=HEC_LISTING, source_domain="www.hec.gov.pk", name="A Scholarship Nobody Lists",
        allowed_path_prefixes=HEC_PREFIXES,
    )
    assert result == DetailLinkResult(url=None, reason=NO_DETAIL_LINK)


# -- EACEA-shaped catalogue: every reason class ----------------------------------------------------------------------------


def test_eacea_a_relative_link_on_the_registered_host_inside_the_prefix_is_found():
    result = _eacea("Alpha Joint Master Programme")
    assert result.url == "https://www.eacea.ec.europa.eu/scholarships/emjmd-catalogue_en/alpha-programme"
    assert result.reason is None and result.found


def test_eacea_a_link_to_another_domain_is_off_domain_and_never_followed():
    result = _eacea("Beta Joint Master Programme")
    assert result.url is None and result.reason == OFF_DOMAIN_LINK and not result.found


def test_eacea_a_link_outside_the_allowed_path_prefixes_is_outside_prefix():
    result = _eacea("Gamma Joint Master Programme")
    assert result.url is None and result.reason == OUTSIDE_PREFIX


def test_eacea_a_card_with_two_different_links_is_ambiguous_and_none_is_picked():
    assert _eacea("Delta Joint Master Programme") == DetailLinkResult(url=None, reason=AMBIGUOUS_LINK)


def test_eacea_two_anchors_with_the_name_and_different_urls_are_ambiguous():
    assert _eacea("Epsilon Joint Master Programme") == DetailLinkResult(url=None, reason=AMBIGUOUS_LINK)


def test_eacea_a_name_with_no_link_at_all_has_no_detail_link():
    assert _eacea("Zeta Joint Master Programme") == DetailLinkResult(url=None, reason=NO_DETAIL_LINK)


def test_eacea_a_link_to_the_listing_page_itself_is_not_a_detail_page():
    assert _eacea("Eta Joint Master Programme") == DetailLinkResult(url=None, reason=NO_DETAIL_LINK)


def test_eacea_the_same_url_twice_is_one_distinct_url_and_is_found():
    result = _eacea("Theta Joint Master Programme")
    assert result.url == "https://www.eacea.ec.europa.eu/scholarships/emjmd-catalogue_en/theta-programme"  # fragment dropped


# -- host, prefix and listing-URL rules ------------------------------------------------------------------------------------


def _page(*anchors):
    return "<html><body>" + "".join(anchors) + "</body></html>"


def _one(html, name="Fund Alpha", *, domain="www.example.org", prefixes=(), listing="https://www.example.org/list"):
    return find_detail_link(html, listing_url=listing, source_domain=domain, name=name, allowed_path_prefixes=prefixes)


def test_www_and_non_www_forms_of_the_registered_host_are_the_same_host():
    html = _page('<a href="https://www.example.org/p/alpha">Fund Alpha</a>')
    assert _one(html, domain="example.org").url == "https://www.example.org/p/alpha"
    assert _one(_page('<a href="https://example.org/p/alpha">Fund Alpha</a>'), domain="www.example.org").found


def test_a_subdomain_of_the_registered_host_is_another_host():
    result = _one(_page('<a href="https://news.example.org/alpha">Fund Alpha</a>'))
    assert result == DetailLinkResult(url=None, reason=OFF_DOMAIN_LINK)


def test_http_and_https_are_both_accepted_and_other_schemes_are_ignored():
    assert _one(_page('<a href="http://www.example.org/p/alpha">Fund Alpha</a>')).found
    for href in ("mailto:a@example.org", "javascript:void(0)", "tel:123", "#top", ""):
        assert _one(_page(f'<a href="{href}">Fund Alpha</a>')) == DetailLinkResult(url=None, reason=NO_DETAIL_LINK), href


def test_empty_prefixes_accept_any_path_and_a_set_prefix_is_enforced():
    html = _page('<a href="/anything/at/all">Fund Alpha</a>')
    assert _one(html, prefixes=()).found
    assert _one(html, prefixes=("/p/",)) == DetailLinkResult(url=None, reason=OUTSIDE_PREFIX)
    assert _one(_page('<a href="/p/alpha">Fund Alpha</a>'), prefixes=("/x/", "/p/")).found


def test_an_accepted_url_wins_over_an_off_domain_link_for_the_same_name():
    html = _page('<a href="https://other.example.net/a">Fund Alpha</a>', '<a href="/p/alpha">Fund Alpha</a>')
    assert _one(html).url == "https://www.example.org/p/alpha"


def test_off_domain_outranks_outside_prefix_when_nothing_is_accepted():
    html = _page('<a href="/other/alpha">Fund Alpha</a>', '<a href="https://other.example.net/a">Fund Alpha</a>')
    assert _one(html, prefixes=("/p/",)).reason == OFF_DOMAIN_LINK


def test_the_name_matches_ignoring_case_and_whitespace_only():
    html = _page('<a href="/p/alpha">FUND   alpha</a>')
    assert _one(html).found
    assert _one(_page('<a href="/p/alpha">Fund Beta</a>')).reason == NO_DETAIL_LINK
    # the name must stand as whole words: "Eta" is not "Theta" or "Beta", "Fund Alpha" is not "Fund Alphabet"
    assert _one(_page('<a href="/p/alphabet">Fund Alphabet</a>')) == DetailLinkResult(url=None, reason=NO_DETAIL_LINK)
    assert _one(_page('<a href="/p/theta">Theta</a>'), name="Eta") == DetailLinkResult(url=None, reason=NO_DETAIL_LINK)
    assert _one(_page('<a href="/p/alpha">The Fund Alpha, 2027 edition</a>')).found


def test_a_name_too_short_to_identify_anything_is_never_matched():
    assert _one(_page('<a href="/p/a">A</a>'), name="A") == DetailLinkResult(url=None, reason=NO_DETAIL_LINK)
    assert _one(_page('<a href="/p/a">anything</a>'), name="") == DetailLinkResult(url=None, reason=NO_DETAIL_LINK)


def test_the_enclosing_card_is_looked_at_for_at_most_three_levels():
    inside = '<div><div><div><span>Fund Alpha</span><a href="/p/alpha"><i></i></a></div></div></div>'
    assert _one(_page(inside)).found  # the name is in the card, one level above the anchor
    far = '<div class="x"><span>Fund Alpha</span><div><div><div><a href="/p/alpha"><i></i></a></div></div></div></div>'
    assert _one(_page(far)) == DetailLinkResult(url=None, reason=NO_DETAIL_LINK)  # four levels up: not a card of this anchor


def test_a_wide_container_holding_other_records_is_never_a_card():
    html = _page(
        '<ul><li><span>Fund Alpha</span></li><li><span>Fund Beta</span><a href="/p/beta"><i></i></a></li></ul>'
    )
    result = find_detail_link(
        html, listing_url="https://www.example.org/list", source_domain="www.example.org", name="Fund Alpha",
        other_names=["Fund Beta"],
    )
    assert result == DetailLinkResult(url=None, reason=NO_DETAIL_LINK)  # Beta's anchor is Beta's, not Alpha's


def test_the_function_is_pure_and_deterministic():
    first = _eacea("Alpha Joint Master Programme")
    assert first == _eacea("Alpha Joint Master Programme")
    assert find_detail_links(
        EACEA_HTML, listing_url=EACEA_LISTING, source_domain="www.eacea.ec.europa.eu", names=EACEA_NAMES,
        allowed_path_prefixes=EACEA_PREFIXES,
    ).keys() == set(EACEA_NAMES)
