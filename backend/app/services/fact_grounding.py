"""Deterministic fact grounding (004 FR-VERIFY-1, FR-VERIFY-9; ADR-0017 decision 3; research R-06).

The extraction model returns a verbatim `evidence` quote with each fact. A fact becomes `known` only when

1. its quote is found in the fetched page text (case and whitespace aside) AND passes the existing `ground_check` at
   threshold 1.0 (every significant word of the quote is on the page), and
2. the fact's value occurs inside the quote.

The model's own `confidence` and `value_status` labels are ignored in both directions (audit T-07): nothing the model
claims about itself decides anything. A grounded fact carries its quote, trimmed to 300 characters, as its evidence
snippet; an ungrounded fact is `unknown` and has no snippet. Dates are parsed from the QUOTE with a small explicit
grammar (ISO date or datetime, `D Month YYYY`, `Month D, YYYY`; `D/M/YYYY` is ambiguous between day-first and month-first
and is rejected: a wrong deadline is worse than an unknown one). A page longer than the model input limit is flagged
`truncated`, so the part the model never saw cannot silently count (audit P4-EL-3).

006: for a page SET each fact is grounded against one page's own text at a time (`ground_facts_for_set`), never against
the pages joined together, and names the first page that holds its quote. `scan_sibling_deadlines` (plan P-19) reads the
dates of deadline sentences so that pages which disagree can block a promotion; it never supplies a date.

Pure functions: no database, no network, no provider."""

import calendar
import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from app.core.config import settings
from app.data.reference.countries import COUNTRIES, lookup_alias
from app.data.reference.keywords import DEADLINE_PHRASES
from app.services.country import CountryResult, country_parts, normalize_country_value
from app.tools.extract_requirements import ExtractedFundingDetails, ExtractedRequirement, ExtractedScholarshipData, SetPage
from app.tools.ground_check import ground_check

__all__ = [
    "ELIGIBILITY_CATEGORIES",
    "GroundedFunding",
    "GroundedPage",
    "GroundedRequirement",
    "SNIPPET_MAX",
    "DeadlineScan",
    "explain_requirement",
    "ScannedDeadline",
    "ground_facts",
    "ground_facts_for_set",
    "scan_sibling_deadlines",
    "qualification",
    "parse_dates",
    "quote_is_grounded",
]

SNIPPET_MAX = 300

# Every requirement category except `other` can carry eligibility (ADR-0017 decision 4).
ELIGIBILITY_CATEGORIES = frozenset(
    {"eligibility", "academic", "gpa", "language", "test", "age", "experience", "nationality", "research"}
)
_NON_DATE_KINDS = frozenset({"rolling", "not_applicable"})

_MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4, "apr": 4, "may": 5,
    "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}
_MONTH = r"(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec)"
_ISO_RE = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_DAY_MONTH_RE = re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH}\.?,?\s+(\d{{4}})(?!\d)", re.IGNORECASE)
_MONTH_DAY_RE = re.compile(rf"(?<![a-z]){_MONTH}\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})(?!\d)", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")
_WORD_RE = re.compile(r"[a-z0-9]+")
_ZERO_WIDTH_RE = re.compile("[\u200b\u200c\u200d\ufeff]")
_SENTENCE_END_RE = re.compile(r"(?<=[.!?;])\s+")
_ABBREVIATION_END_RE = re.compile(rf"\b(?:{_MONTH}|a\.m|p\.m)\.$", re.IGNORECASE)
_OLD_CYCLE_MONTHS = 9  # plan P-19


@dataclass(frozen=True)
class GroundedRequirement:
    category: str
    key: str
    value: Any
    mandatory: bool
    grounded: bool
    value_status: str  # `known` only when grounded
    confidence: str  # `verified` only when grounded, `inferred` for a value the model gave but the page does not back
    snippet: str | None
    evidence_url: str | None = None  # 006: the page of the set the quote was found in


@dataclass(frozen=True)
class GroundedFunding:
    fields: dict[str, Any]  # the non-null funding fields, without the model's own labels
    snippet: str
    evidence_url: str | None = None


@dataclass(frozen=True)
class GroundedPage:
    truncated: bool
    deadline_kind: str | None  # date | rolling | not_applicable | None (unknown)
    deadline: date | None
    deadline_snippet: str | None
    requirements: list[GroundedRequirement] = field(default_factory=list)
    funding: GroundedFunding | None = None
    closing_snippet: str | None = None
    eligibility_grounded_count: int = 0
    countries: CountryResult | None = None  # host countries, only when every one is named on the page (004 R-4)
    deadline_evidence_url: str | None = None
    closing_evidence_url: str | None = None


def _normalize(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip().lower()


def quote_is_grounded(quote: str | None, page_text: str) -> bool:
    """The quote is on the page (case and whitespace aside) and passes `ground_check` at 1.0."""
    if not quote or not quote.strip():
        return False
    if _normalize(quote) not in _normalize(page_text):
        return False
    return ground_check(quote, [page_text], threshold=1.0).grounded


def _snippet(quote: str) -> str:
    quote = quote.strip()
    return quote if len(quote) <= SNIPPET_MAX else quote[: SNIPPET_MAX - 3] + "..."


def parse_dates(text: str) -> list[date]:
    """Every date the grammar accepts in `text`, in order of appearance, without repeats. An impossible date is skipped."""
    found: list[tuple[int, date]] = []

    def add(position: int, year: int, month: int, day: int) -> None:
        try:
            found.append((position, date(year, month, day)))
        except ValueError:
            return

    for m in _ISO_RE.finditer(text):
        add(m.start(), int(m.group(1)), int(m.group(2)), int(m.group(3)))
    for m in _DAY_MONTH_RE.finditer(text):
        add(m.start(), int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1)))
    for m in _MONTH_DAY_RE.finditer(text):
        add(m.start(), int(m.group(3)), _MONTHS[m.group(1).lower()], int(m.group(2)))
    ordered: list[date] = []
    for _, value in sorted(found, key=lambda item: item[0]):
        if value not in ordered:
            ordered.append(value)
    return ordered


def _number_in(value: float | int, quote_norm: str) -> bool:
    candidates = {repr(value), str(value)}
    if isinstance(value, float) and value.is_integer():
        candidates.add(str(int(value)))
    return any(re.search(rf"(?<![\d.]){re.escape(c)}(?!\d)", quote_norm) for c in candidates)


def _value_in_quote(requirement: ExtractedRequirement, quote_norm: str) -> bool:
    value = requirement.value
    if value is None or isinstance(value, bool):
        # A requirement that is only present (a document, a yes/no): one of its key words must be in the quote.
        words = [w for w in _WORD_RE.findall(requirement.key.lower().replace("_", " ")) if len(w) >= 3]
        return bool(words) and any(w in quote_norm for w in words)
    if isinstance(value, (int, float)):
        return _number_in(value, quote_norm)
    if isinstance(value, (list, tuple)):  # e.g. eligible nationalities: every item must be in the quote
        items = [_normalize(str(item)) for item in value]
        return bool(items) and all(item and item in quote_norm for item in items)
    text = _normalize(str(value))
    return bool(text) and text in quote_norm


# A qualifier the model attached to a requirement the page DOES state ("only for applicants from ...", "not applicable") is kept;
# the model's `known` / `unknown` claims about itself are not.
_QUALIFIERS = frozenset({"conditional", "not_applicable", "conflicting"})


def _grounded_status(model_status: str) -> str:
    return model_status if model_status in _QUALIFIERS else "known"


def _ground_requirement(page_text: str, requirement: ExtractedRequirement) -> GroundedRequirement:
    quote = requirement.evidence
    grounded = quote_is_grounded(quote, page_text) and _value_in_quote(requirement, _normalize(quote or ""))
    given = requirement.value is not None
    return GroundedRequirement(
        category=requirement.category,
        key=requirement.key,
        value=requirement.value,
        mandatory=requirement.mandatory,
        grounded=grounded,
        value_status=_grounded_status(requirement.value_status) if grounded else "unknown",
        confidence="verified" if grounded else ("inferred" if given else "unknown"),
        snippet=_snippet(quote) if grounded and quote else None,
    )


def explain_requirement(page_text: str, requirement: ExtractedRequirement) -> dict:
    """Why one extracted requirement does or does not count (the 006 `probe` command): the two grounding checks, the
    result, and the first reason it does not count towards eligibility (None when it does)."""
    quote = requirement.evidence
    quote_in_page = quote_is_grounded(quote, page_text)
    value_in_quote = bool(quote) and _value_in_quote(requirement, _normalize(quote or ""))
    grounded = _ground_requirement(page_text, requirement).grounded
    if not (quote or "").strip():
        reason = "no_quote"
    elif not quote_in_page:
        reason = "quote_not_in_page"
    elif not value_in_quote:
        reason = "value_not_in_quote"
    elif requirement.category not in ELIGIBILITY_CATEGORIES:
        reason = "category_not_eligibility"
    else:
        reason = None
    return {
        "category": requirement.category, "value": requirement.value, "quote_in_page": quote_in_page,
        "value_in_quote": value_in_quote, "grounded": grounded, "first_failing_reason": reason,
    }


def _ground_funding(page_text: str, funding: ExtractedFundingDetails | None) -> GroundedFunding | None:
    if funding is None or not quote_is_grounded(funding.evidence, page_text):
        return None
    quote_norm = _normalize(funding.evidence or "")
    fields = {
        name: value
        for name, value in funding.model_dump(exclude={"value_status", "confidence", "evidence"}).items()
        if value is not None
    }
    texts = [_normalize(str(v)) for v in fields.values() if isinstance(v, str) and v.strip()]
    if not any(t in quote_norm for t in texts):
        return None  # the quote is on the page but states none of the funding values
    return GroundedFunding(fields=fields, snippet=_snippet(funding.evidence or ""))


def _ground_deadline(page_text: str, extracted: ExtractedScholarshipData) -> tuple[str | None, date | None, str | None]:
    kind = (extracted.deadline_kind or "").strip().lower() or None
    quote = extracted.deadline_evidence
    if kind in _NON_DATE_KINDS:
        if quote_is_grounded(quote, page_text):
            return kind, None, _snippet(quote or "")
        return None, None, None
    if kind not in (None, "date") or not extracted.deadline:
        return None, None, None
    stated = parse_dates(extracted.deadline.strip()[:10])  # an ISO datetime counts by its first 10 characters
    if not stated or not quote_is_grounded(quote, page_text):
        return None, None, None
    if stated[0] in parse_dates(quote or ""):
        return "date", stated[0], _snippet(quote or "")
    return None, None, None


def _ground_countries(page_text: str, raw: str | None) -> CountryResult | None:
    """The extracted host countries, kept only when EVERY recognised country is named on the page (its own text or its official
    name, as whole words). A partly grounded list is not stored; group names are never grounded (they are not countries)."""
    if not raw:
        return None
    result = normalize_country_value(raw, grounded=True)
    if not result.codes:
        return None
    page = _normalize(page_text)
    for part in country_parts(raw):
        code = lookup_alias(part)
        if code is None:
            continue
        names = {_normalize(part), _normalize(COUNTRIES[code])}
        if not any(re.search(rf"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])", page) for n in names):
            return None
    return CountryResult(codes=result.codes, value_status="known", groups=[], groups_status=None)


def qualification(page: GroundedPage) -> str | None:
    """The reason a freshly grounded page does NOT qualify its record for `verified` (ADR-0013 decision 1), or None when it
    does: the page was not truncated, the deadline is a known date or a grounded non-date state with its quote, and at least
    one eligibility requirement is grounded. The same conditions, in the same order, as `promote_to_verified` re-checks from
    the stored data; the `record_trust` eval scores this rule."""
    if page.truncated:
        return "page_truncated"
    if page.deadline_kind is None or not (page.deadline_snippet or "").strip():
        return "no_deadline"
    if page.eligibility_grounded_count < 1:
        return "no_eligibility"
    return None


def ground_facts(page_text: str, extracted: ExtractedScholarshipData, *, max_input_chars: int | None = None) -> GroundedPage:
    """Ground every fact of `extracted` against `page_text` (the text the extractor was given)."""
    limit = settings.confirm_model_input_chars if max_input_chars is None else max_input_chars
    requirements = [_ground_requirement(page_text, r) for r in extracted.requirements]
    kind, deadline, deadline_snippet = _ground_deadline(page_text, extracted)
    closing = extracted.closing_evidence
    return GroundedPage(
        truncated=len(page_text) > limit,
        deadline_kind=kind,
        deadline=deadline,
        deadline_snippet=deadline_snippet,
        requirements=requirements,
        funding=_ground_funding(page_text, extracted.funding_details),
        closing_snippet=_snippet(closing) if quote_is_grounded(closing, page_text) and closing else None,
        countries=_ground_countries(page_text, extracted.country),
        eligibility_grounded_count=sum(1 for r in requirements if r.grounded and r.value_status == "known" and r.category in ELIGIBILITY_CATEGORIES),
    )


def ground_facts_for_set(
    pages: Sequence[SetPage], extracted: ExtractedScholarshipData, *, max_input_chars: int | None = None
) -> GroundedPage:
    """Ground every fact of `extracted` against the page set, ONE page at a time (006 FR-PAGES-4, FR-PAGES-5). `pages` are
    the pages the model was shown, in position order. Each fact takes the first page whose own text grounds it, so a
    quote that spans two pages grounds nowhere. A page over the input limit makes the whole set `truncated`."""
    per_page = [(page.url, ground_facts(page.text, extracted, max_input_chars=max_input_chars)) for page in pages]
    requirements = []
    for index in range(len(extracted.requirements)):
        found = next(
            (replace(g.requirements[index], evidence_url=url) for url, g in per_page if g.requirements[index].grounded), None
        )
        requirements.append(found or per_page[0][1].requirements[index])
    deadline_url, deadline_page = next(((u, g) for u, g in per_page if g.deadline_kind is not None), (None, None))
    closing_url, closing = next(((u, g.closing_snippet) for u, g in per_page if g.closing_snippet), (None, None))
    funding = next((replace(g.funding, evidence_url=u) for u, g in per_page if g.funding is not None), None)
    return GroundedPage(
        truncated=any(g.truncated for _, g in per_page),
        deadline_kind=deadline_page.deadline_kind if deadline_page else None,
        deadline=deadline_page.deadline if deadline_page else None,
        deadline_snippet=deadline_page.deadline_snippet if deadline_page else None,
        requirements=requirements,
        funding=funding,
        closing_snippet=closing,
        countries=next((g.countries for _, g in per_page if g.countries is not None), None),
        eligibility_grounded_count=sum(
            1 for r in requirements if r.grounded and r.value_status == "known" and r.category in ELIGIBILITY_CATEGORIES
        ),
        deadline_evidence_url=deadline_url,
        closing_evidence_url=closing_url,
    )


@dataclass(frozen=True)
class ScannedDeadline:
    deadline: date
    url: str
    quote: str


@dataclass(frozen=True)
class DeadlineScan:
    conflicts: list[ScannedDeadline] = field(default_factory=list)  # block the promotion
    old_cycle: list[ScannedDeadline] = field(default_factory=list)  # ignored: an earlier round's date


def _sentences(text: str) -> list[str]:
    """Sentences, erring on the side of keeping them together: a split after "Mar." or "p.m.", or before a lower-case
    letter or a digit, is not a sentence end (a date cut off from its phrase would go unseen)."""
    sentences: list[str] = []
    for part in _SENTENCE_END_RE.split(_ZERO_WIDTH_RE.sub("", text)):
        if sentences and part and (part[0].islower() or part[0].isdigit() or _ABBREVIATION_END_RE.search(sentences[-1])):
            sentences[-1] = f"{sentences[-1]} {part}"
        else:
            sentences.append(part)
    return sentences


def _quote_showing(sentence: str, stated: date) -> str:
    """A verbatim piece of the sentence, at most the snippet length, that contains the date: a flattened page can put a
    long menu in front of it."""
    if len(sentence) <= SNIPPET_MAX:
        return sentence.strip()
    matches = (m for pattern in (_ISO_RE, _DAY_MONTH_RE, _MONTH_DAY_RE) for m in pattern.finditer(sentence))
    position = next((m.start() for m in matches if parse_dates(m.group()) == [stated]), 0)
    return _snippet(sentence[max(0, position - SNIPPET_MAX // 2) :])


def _months_before(day: date, months: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def scan_sibling_deadlines(pages: Sequence[SetPage], model_deadline: date | None, *, today: date) -> DeadlineScan:
    """The dates that deadline sentences of the pages state and that differ from the extracted, grounded deadline (plan
    P-19). A date already past AND at least nine months before it belongs to an old cycle and is set apart; every other
    different date is a conflict. `model_deadline` None means the grounded answer is not a date ("rolling", no
    deadline): then every stated date is a conflict, as there is nothing to measure an old cycle from. This only ever
    vetoes: nothing here picks or replaces a deadline."""
    phrases = [re.compile(rf"\b{re.escape(p)}") for p in DEADLINE_PHRASES["en"]]
    threshold = None if model_deadline is None else _months_before(model_deadline, _OLD_CYCLE_MONTHS)
    found: dict[date, ScannedDeadline] = {}
    for page in pages:
        for sentence in _sentences(page.text):
            normal = _normalize(sentence)
            if not any(p.search(normal) for p in phrases):
                continue
            for stated in parse_dates(sentence):
                if stated != model_deadline:
                    found.setdefault(stated, ScannedDeadline(stated, page.url, _quote_showing(sentence, stated)))
    old = [d for d in found.values() if threshold is not None and d.deadline < today and d.deadline <= threshold]
    return DeadlineScan(conflicts=[d for d in found.values() if d not in old], old_cycle=old)
