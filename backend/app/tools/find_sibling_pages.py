"""`find_sibling_pages` tool (006 FR-PAGES-1, FR-PAGES-2, FR-PAGES-5; plan P-1, P-3; research R-1).

A record's found page often states only part of its facts; the rest is on a few sibling pages of the same programme.
This is a pure function over the found page's HTML: no fetch, no model, no database.

A link is a candidate only when it is on the source's registered host (after the shared `www.` normalisation), inside
`allowed_path_prefixes` when any are set, and inside the PROGRAMME PATH, which is the directory of the found page (so a
nested programme works and its parent directory is not a sibling). A host the operator approved in addition is accepted
inside its own path prefix. Never the found page itself, never the listing page, never a file (PDF, document, image).

The role comes from the URL's last segment OR the anchor text (the two often disagree). Links with a role are returned in
the fixed role order, then document order, and cut at the cap, which COUNTS the found page. Every other link is returned
with a reason class: nothing is guessed, and the model is never the source of a link."""

import re
from dataclasses import dataclass, field
from urllib.parse import unquote, urldefrag, urljoin, urlparse

from bs4 import BeautifulSoup

from app.core.config import settings
from app.core.hosts import normalize_host
from app.data.reference.keywords import PAGE_ROLES, ROLE_KEYWORDS

__all__ = ["SiblingPages", "find_sibling_pages"]

NOT_A_LINK = "not_a_link"
INTRO_PAGE = "intro_page"
LISTING_PAGE = "listing_page"
OFF_DOMAIN = "off_domain"
OUTSIDE_PREFIX = "outside_prefix"
OTHER_DIRECTORY = "other_directory"
NOT_A_PAGE = "not_a_page"
OTHER_ROLE = "other"
SKIPPED_CAP = "skipped_cap"

_MAX_EXCLUDED = 10
_PAGE_EXTENSIONS = frozenset({"", "aspx", "html", "htm"})
_IGNORED_SCHEMES = ("#", "javascript:", "mailto:", "tel:", "data:")


@dataclass(frozen=True)
class SiblingPages:
    """Unpacks as `(pages, rejected)`. `capped` repeats the `skipped_cap` links with the role they would have had.
    `excluded` repeats the links refused for their host or prefix that would have had a role, so a record can show that
    such a page exists and was not read (at most ten)."""

    pages: list[tuple[str, str]]  # (url, role), in fetch order
    rejected: list[tuple[str, str]]  # (url, reason class)
    capped: list[tuple[str, str]] = field(default_factory=list)  # (url, role)
    excluded: list[tuple[str, str]] = field(default_factory=list)  # (url, role)

    def __iter__(self):
        return iter((self.pages, self.rejected))


def _key(url: str) -> tuple[str, str, str]:
    parsed = urlparse(urldefrag(url)[0])
    return (normalize_host(parsed.netloc), parsed.path.rstrip("/").lower(), parsed.query)


def _words(text: str) -> str:
    return " ".join(re.sub(r"[-_]+", " ", text).split()).lower()


def _role(url: str, anchor_text: str, languages: tuple[str, ...]) -> str | None:
    segment = unquote(urlparse(url).path.rsplit("/", 1)[-1])
    slug = _words(segment.rsplit(".", 1)[0] if "." in segment else segment)
    text = _words(anchor_text)
    for role in PAGE_ROLES:
        for language in languages:
            slug_words, text_words = ROLE_KEYWORDS.get(language, {}).get(role, ((), ()))
            if any(re.search(rf"\b{w}", slug) for w in slug_words) or any(re.search(rf"\b{w}", text) for w in text_words):
                return role
    return None


def _refusal(url, found_url, listing_url, host, prefixes, extra_hosts) -> str | None:
    """Why this absolute URL may not be a sibling, or None when it may."""
    parsed = urlparse(url)
    if _key(url) == _key(found_url):
        return INTRO_PAGE
    if listing_url and _key(url) == _key(listing_url):
        return LISTING_PAGE
    path = parsed.path
    traversal = ".." in unquote(path).split("/")  # a dot segment, plain or encoded, can leave the directory
    link_host = normalize_host(parsed.netloc)
    if link_host != host:
        approved = any(link_host == normalize_host(h) and path.startswith(prefix) for h, prefix in extra_hosts)
        if not approved:
            return OFF_DOMAIN
        if traversal:
            return OTHER_DIRECTORY
    else:
        if prefixes and not any(path.startswith(prefix) for prefix in prefixes):
            return OUTSIDE_PREFIX
        found_path = urlparse(found_url).path
        programme = found_path[: found_path.rfind("/") + 1] or "/"
        if traversal or not path.startswith(programme):
            return OTHER_DIRECTORY
    last = path.rsplit("/", 1)[-1]
    extension = last.rsplit(".", 1)[1].lower() if "." in last else ""
    return None if extension in _PAGE_EXTENSIONS else NOT_A_PAGE


def find_sibling_pages(
    found_url: str,
    html: str,
    source_domain: str,
    prefixes: tuple[str, ...] | list[str],
    extra_hosts: tuple[tuple[str, str], ...] = (),
    languages: tuple[str, ...] = ("en",),
    cap: int | None = None,
    *,
    listing_url: str | None = None,
) -> SiblingPages:
    """The sibling pages of `found_url`, from its HTML. `extra_hosts` are operator-approved `(host, path prefix)` pairs.
    `cap` (default `CONFIRM_MAX_PAGES`) counts the found page, so at most `cap - 1` siblings are returned."""
    cap = settings.confirm_max_pages if cap is None else cap
    host = normalize_host(source_domain)
    rejected: list[tuple[str, str]] = []
    order: dict[tuple, int] = {}  # the position of a link's first anchor
    candidates: dict[tuple, tuple[str, str | None]] = {}
    refused_seen: set = set()
    excluded: dict[str, str] = {}

    for index, tag in enumerate(BeautifulSoup(html or "", "html.parser").find_all("a", href=True)):
        href = tag["href"].strip()
        if not href or href.lower().startswith(_IGNORED_SCHEMES):
            url, reason = href, NOT_A_LINK
        else:
            url = urldefrag(urljoin(found_url, href))[0]
            if urlparse(url).scheme not in ("http", "https"):
                reason = NOT_A_LINK
            else:
                reason = _refusal(url, found_url, listing_url, host, tuple(prefixes), extra_hosts)
        if reason is not None:
            if (url, reason) not in refused_seen:
                refused_seen.add((url, reason))
                rejected.append((url, reason))
            if reason in (OFF_DOMAIN, OUTSIDE_PREFIX) and url not in excluded and len(excluded) < _MAX_EXCLUDED:
                role = _role(url, tag.get_text(" "), languages)
                if role is not None:
                    excluded[url] = role
            continue
        key = _key(url)
        order.setdefault(key, index)
        known = candidates.get(key)
        if known is None or known[1] is None:  # a later anchor of the same page may be the one that names its role
            candidates[key] = (known[0] if known else url, _role(url, tag.get_text(" "), languages))

    with_role = sorted(
        ((PAGE_ROLES.index(role), order[key], url, role) for key, (url, role) in candidates.items() if role is not None),
    )
    rejected += [(url, OTHER_ROLE) for url, role in candidates.values() if role is None]
    ranked = [(url, role) for _, _, url, role in with_role]
    keep = max(cap - 1, 0)
    capped = ranked[keep:]
    rejected += [(url, SKIPPED_CAP) for url, _ in capped]
    return SiblingPages(pages=ranked[:keep], rejected=rejected, capped=capped, excluded=list(excluded.items()))
