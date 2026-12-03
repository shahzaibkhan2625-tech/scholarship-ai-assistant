"""004 T479 (FR-SRC-1, FR-SRC-2, research R-15): the shared host helper.

Pure functions, no database and no network. One normalisation is used everywhere a host is compared, so
`www.` and non-`www.` forms of a site are the same host and a sub-domain of a host is not "a different site"."""

import pytest

from app.core.hosts import is_same_or_subdomain, normalize_host


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("example.org", "example.org"),
        ("WWW.Example.ORG", "example.org"),
        ("www.hec.gov.pk", "hec.gov.pk"),
        ("www.eacea.ec.europa.eu", "eacea.ec.europa.eu"),
        ("user:secret@www.example.org:8080", "example.org"),
        ("example.org:443", "example.org"),
        ("www2.example.org", "www2.example.org"),  # only a literal leading "www." is dropped
        ("awww.example.org", "awww.example.org"),
        ("www.www.example.org", "www.example.org"),  # exactly one leading "www."
        ("example.org.", "example.org"),  # a trailing root dot is the same host
    ],
)
def test_normalize_host(raw, expected):
    assert normalize_host(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", "@", ":80", "user@"])
def test_normalize_host_gives_an_empty_string_for_nothing_usable(raw):
    assert normalize_host(raw) == ""


@pytest.mark.parametrize("raw", ["[", "[::1", "www.", "://", "a b c", "\u0000"])
def test_normalize_host_never_raises_on_malformed_input(raw):
    assert isinstance(normalize_host(raw), str)


def test_normalize_host_does_not_reduce_a_bare_www_to_a_host():
    # "www." alone has nothing after the prefix: it must not turn into a different, empty-looking site by accident.
    assert normalize_host("www.") == ""


@pytest.mark.parametrize(
    ("host", "own", "expected"),
    [
        ("example.org", "example.org", True),  # the host itself
        ("www.example.org", "example.org", True),  # `www.` is the same host
        ("example.org", "www.example.org", True),
        ("news.example.org", "example.org", True),  # a sub-domain of the page's own host
        ("a.b.example.org", "example.org", True),
        ("news.example.org", "www.example.org", True),
        ("example.org", "news.example.org", False),  # the PARENT of a sub-domain is another site
        ("other.example.org", "news.example.org", False),  # a sibling sub-domain
        ("notexample.org", "example.org", False),  # a look-alike that merely ends with the same letters
        ("example.org.evil.com", "example.org", False),
        ("", "example.org", False),
        ("example.org", "", False),
    ],
)
def test_is_same_or_subdomain(host, own, expected):
    assert is_same_or_subdomain(host, own) is expected
