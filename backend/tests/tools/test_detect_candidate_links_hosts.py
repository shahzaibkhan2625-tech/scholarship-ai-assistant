"""004 T480 (FR-SRC-1, FR-SRC-2; audit P4-DL-2): host comparison in the candidate-link detector.

Pure function, no database and no network. The registry keeps `www.` in its domains (`www.hec.gov.pk`,
`www.eacea.ec.europa.eu`) while the detector compares hosts with `www.` removed; a link back to a registered source
was therefore proposed as a new candidate. A sub-domain of the page's own host was also counted as a different site."""

from app.tools.detect_candidate_links import MAX_CANDIDATE_LINKS_PER_FETCH, find_candidate_links


def _page(*hrefs: str) -> str:
    anchors = "".join(f'<a href="{href}">Scholarship programme {n}</a>' for n, href in enumerate(hrefs))
    return f"<html><body>{anchors}</body></html>"


def _domains(html: str, source_url: str, known: set[str]) -> list[str]:
    return [signal.domain for signal in find_candidate_links(html, source_url=source_url, known_domains=known)]


def test_a_link_back_to_a_registered_www_source_is_not_a_candidate():
    # known_domains exactly as the connector builds it: the raw registry domains, which keep `www.`
    known = {"www.hec.gov.pk", "www.eacea.ec.europa.eu"}
    html = _page(
        "https://hec.gov.pk/scholarships",
        "https://www.hec.gov.pk/scholarships/other",
        "https://eacea.ec.europa.eu/scholarships/emjmd",
    )
    assert _domains(html, "https://www2.daad.de/en/scholarships/", known) == []


def test_a_link_to_a_registered_non_www_source_still_matches_a_www_link():
    html = _page("https://www.known-fund.example.org/apply")
    assert _domains(html, "https://other.example.com/list", {"known-fund.example.org"}) == []


def test_an_unknown_www_link_is_one_candidate_with_the_www_removed_from_its_domain():
    html = _page("https://www.new-fund.example.org/apply", "https://new-fund.example.org/apply/2")
    assert _domains(html, "https://other.example.com/list", set()) == ["new-fund.example.org"]


def test_a_link_to_a_subdomain_of_the_pages_own_host_is_not_a_candidate():
    html = _page("https://news.example.org/scholarships", "https://a.b.example.org/scholarships")
    assert _domains(html, "https://www.example.org/list", set()) == []
    assert _domains(html, "https://example.org/list", set()) == []


def test_a_link_to_the_parent_domain_or_a_sibling_subdomain_is_still_a_candidate():
    html = _page("https://example.org/scholarships", "https://other.example.org/scholarships")
    assert _domains(html, "https://news.example.org/list", set()) == ["example.org", "other.example.org"]


def test_a_lookalike_host_is_not_treated_as_a_subdomain():
    html = _page("https://notexample.org/scholarships")
    assert _domains(html, "https://www.example.org/list", set()) == ["notexample.org"]


def test_the_denylist_and_the_per_fetch_cap_are_unchanged():
    html = '<html><body><a href="https://www.facebook.com/fund">Scholarship page</a></body></html>'
    assert _domains(html, "https://other.example.com/list", set()) == []

    many = _page(*(f"https://fund{n}.example.org/apply" for n in range(MAX_CANDIDATE_LINKS_PER_FETCH + 5)))
    assert len(_domains(many, "https://other.example.com/list", set())) == MAX_CANDIDATE_LINKS_PER_FETCH
