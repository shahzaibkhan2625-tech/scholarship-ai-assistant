"""`find_detail_link` tool (004 FR-VERIFY-3; ADR-0017 decision 2; research R-05): find a record's OWN official page.

A pure function over the listing page's HTML: no fetch, no model, no database. The listing text given to the extraction
model has every `href` removed (audit P4-EL-2), so a link can only come from the markup. An anchor belongs to a record
when its text, or the text of its nearest enclosing card (at most three levels up), contains the record's stored name as
whole words (case and whitespace aside). A container that also holds another record's name is not a card of this record.

A link is accepted only when its host is the source's registered host (after the shared `www.` normalisation: a
sub-domain is another host), its path is inside `allowed_path_prefixes` when any are set, and it is not the listing page
itself. Exactly one distinct accepted URL is "found". Zero, several, an off-domain link or a link outside the prefixes
is a reason class: nothing is ever guessed, and the model is never the source of a link."""

import re
from dataclasses import dataclass
from urllib.parse import urldefrag, urljoin, urlparse

from bs4 import BeautifulSoup

from app.core.hosts import normalize_host

__all__ = [
    "AMBIGUOUS_LINK",
    "NO_DETAIL_LINK",
    "OFF_DOMAIN_LINK",
    "OUTSIDE_PREFIX",
    "DetailLinkResult",
    "find_detail_link",
    "find_detail_links",
]

NO_DETAIL_LINK = "no_detail_link"
AMBIGUOUS_LINK = "ambiguous_link"
OFF_DOMAIN_LINK = "off_domain_link"
OUTSIDE_PREFIX = "outside_prefix"

_MIN_NAME_CHARS = 3
_MAX_CARD_LEVELS = 3
_WHITESPACE_RE = re.compile(r"\s+")
_IGNORED_SCHEMES = ("#", "javascript:", "mailto:", "tel:", "data:")


@dataclass(frozen=True)
class DetailLinkResult:
    url: str | None
    reason: str | None  # None when found

    @property
    def found(self) -> bool:
        return self.url is not None


def _norm(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip().lower()


def _contains_name(text: str, needle: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])", text) is not None


def _resolve(listing_url: str, href: str) -> str | None:
    href = (href or "").strip()
    if not href or href.lower().startswith(_IGNORED_SCHEMES):
        return None
    absolute, _ = urldefrag(urljoin(listing_url, href))
    return absolute if urlparse(absolute).scheme in ("http", "https") else None


def _same_page(a: str, b: str) -> bool:
    def key(url: str) -> tuple[str, str, str]:
        parsed = urlparse(urldefrag(url)[0])
        return (normalize_host(parsed.netloc), parsed.path.rstrip("/"), parsed.query)

    return key(a) == key(b)


class _Listing:
    """The listing parsed once: every resolvable anchor with its URL."""

    def __init__(self, html: str, listing_url: str) -> None:
        self.url = listing_url
        soup = BeautifulSoup(html or "", "html.parser")
        self.anchors = []
        for tag in soup.find_all("a", href=True):
            url = _resolve(listing_url, tag["href"])
            if url is not None:
                self.anchors.append((tag, url))
        self._text_cache: dict[int, str] = {}

    def text(self, node) -> str:
        cached = self._text_cache.get(id(node))
        if cached is None:
            cached = self._text_cache[id(node)] = _norm(node.get_text(" "))
        return cached


def _candidate_urls(listing: _Listing, needle: str, others: list[str]) -> set[str]:
    urls: set[str] = set()
    for tag, url in listing.anchors:
        if _contains_name(listing.text(tag), needle):
            urls.add(url)
            continue
        node = tag.parent
        for _ in range(_MAX_CARD_LEVELS):
            if node is None or getattr(node, "name", None) in (None, "[document]", "html", "body"):
                break
            text = listing.text(node)
            if _contains_name(text, needle):
                if not any(_contains_name(text, other) for other in others):
                    urls.add(url)  # the nearest container holding the name, and no other record's name
                break
            node = node.parent
    return urls


def _classify(urls: set[str], listing_url: str, source_domain: str, prefixes: tuple[str, ...]) -> DetailLinkResult:
    host = normalize_host(source_domain)
    accepted: set[str] = set()
    off_domain = outside = False
    for url in urls:
        if _same_page(url, listing_url):
            continue
        parsed = urlparse(url)
        if normalize_host(parsed.netloc) != host:
            off_domain = True
        elif prefixes and not any(parsed.path.startswith(prefix) for prefix in prefixes):
            outside = True
        else:
            accepted.add(url)
    if len(accepted) == 1:
        return DetailLinkResult(url=next(iter(accepted)), reason=None)
    if len(accepted) > 1:
        return DetailLinkResult(url=None, reason=AMBIGUOUS_LINK)
    if off_domain:
        return DetailLinkResult(url=None, reason=OFF_DOMAIN_LINK)
    if outside:
        return DetailLinkResult(url=None, reason=OUTSIDE_PREFIX)
    return DetailLinkResult(url=None, reason=NO_DETAIL_LINK)


def _find(listing: _Listing, name: str, others: list[str], source_domain: str, prefixes: tuple[str, ...]) -> DetailLinkResult:
    needle = _norm(name or "")
    if len(needle) < _MIN_NAME_CHARS:
        return DetailLinkResult(url=None, reason=NO_DETAIL_LINK)
    other_needles = [o for o in (_norm(n) for n in others) if len(o) >= _MIN_NAME_CHARS and o != needle]
    return _classify(_candidate_urls(listing, needle, other_needles), listing.url, source_domain, prefixes)


def find_detail_link(
    listing_html: str,
    *,
    listing_url: str,
    source_domain: str,
    name: str,
    allowed_path_prefixes: tuple[str, ...] | list[str] = (),
    other_names: list[str] | tuple[str, ...] = (),
) -> DetailLinkResult:
    """The own page of ONE record. `other_names` are the other records of the same source: a container that holds one of
    them is not a card of this record."""
    listing = _Listing(listing_html, listing_url)
    return _find(listing, name, list(other_names), source_domain, tuple(allowed_path_prefixes))


def find_detail_links(
    listing_html: str,
    *,
    listing_url: str,
    source_domain: str,
    names: list[str] | tuple[str, ...],
    allowed_path_prefixes: tuple[str, ...] | list[str] = (),
) -> dict[str, DetailLinkResult]:
    """The own page of every record of one source, parsing the listing once (the other names are the other records)."""
    listing = _Listing(listing_html, listing_url)
    prefixes = tuple(allowed_path_prefixes)
    return {name: _find(listing, name, [n for n in names if n != name], source_domain, prefixes) for name in names}
