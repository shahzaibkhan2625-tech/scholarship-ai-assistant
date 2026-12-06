"""`listing_diff` service (002 US1, T179) — pure, deterministic comparison of a
stored scholarship against a freshly extracted listing candidate.

No DB, no clock, no LLM. Only fields the listing extractor actually emits and
that map to a first-class `Scholarship` column are monitored:
`deadline`, `funding_status`, `degree_level`.

**Known spec gap (FR-MON-3):** "requirement" changes cannot be detected here
(or anywhere in monitoring) because the listing extractor never emits
requirements data — only the three fields above. FR-MON-3 is therefore only
partially covered; this is a real gap, not a claimed full coverage.

004 (FR-DATA-6, audit P4-LD-2, P4-LD-3): an ISO datetime-shaped deadline counts by its date (the first 10 characters), and when the
page text is given a change is reported only if the new value is re-found in that text by a deterministic check (a date the
page states; a degree level or a funding status named by a fixed phrase table). An ungrounded change is ignored for events,
returned separately so the caller can log it, and never overwrites a stored value.

A field the candidate does not state is never a change and is never written:
an absent/unparseable value, or `funding_status == "unknown"` (the extractor's
default when the page says nothing), means "not stated", so stored knowledge
is never degraded to unknown by a listing that is simply silent.
"""

import re
from datetime import date
from typing import Any, Mapping, Protocol

from app.models.scholarship import DegreeLevel, FundingStatus
from app.services.fact_grounding import parse_dates

__all__ = ["MONITORED_FIELDS", "diff_listing_fields", "split_changes"]

_TIME_PART = re.compile(r"[T ]\d{2}(:\d{2}(:\d{2}(\.\d+)?)?)?(Z|[+-]\d{2}(:?\d{2})?)?")

MONITORED_FIELDS = ("deadline", "funding_status", "degree_level")


class _StoredLike(Protocol):
    deadline: date | None
    funding_status: FundingStatus
    degree_level: DegreeLevel | None


def _parse_date(value: Any) -> date | None:
    if not value:
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if len(text) > 10 and _TIME_PART.fullmatch(text[10:]):  # an ISO datetime: the date is its first 10 characters (P4-LD-2)
        text = text[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _coerce_enum(enum_cls, value):
    if value is None:
        return None
    try:
        return enum_cls(value)
    except ValueError:
        return None


def extract_monitored_values(raw: Mapping[str, Any]) -> dict[str, Any]:
    """The typed, stated-only values `raw` carries for the monitored fields."""
    values: dict[str, Any] = {
        "deadline": _parse_date(raw.get("deadline")),
        "degree_level": _coerce_enum(DegreeLevel, raw.get("degree_level")),
        "funding_status": _coerce_enum(FundingStatus, raw.get("funding_status")),
    }
    if values["funding_status"] == FundingStatus.UNKNOWN:
        values["funding_status"] = None
    return {key: value for key, value in values.items() if value is not None}


# Phrases that state a degree level or a funding status on a page (lower case). `other` / `other_combination` have no fixed
# phrase, so a change to them cannot be grounded and is ignored (never guessed).
_DEGREE_PHRASES = {
    DegreeLevel.BS: ("bachelor", "undergraduate", "bsc", "b.sc"),
    DegreeLevel.MS: ("master", "msc", "m.sc", "postgraduate"),
    DegreeLevel.PHD: ("phd", "ph.d", "doctoral", "doctorate"),
}
_FUNDING_PHRASES = {
    FundingStatus.FULLY_FUNDED: ("fully funded", "fully-funded", "full funding", "full scholarship"),
    FundingStatus.SUBSTANTIALLY_FUNDED: ("substantially funded", "substantial funding"),
    FundingStatus.PARTIALLY_FUNDED: ("partially funded", "partially-funded", "partial funding", "partial scholarship"),
    FundingStatus.TUITION_ONLY: ("tuition only", "tuition-only", "tuition fee waiver", "tuition waiver", "tuition fees"),
    FundingStatus.STIPEND_ONLY: ("stipend only", "stipend-only", "monthly stipend", "stipend"),
}


def _grounded(key: str, value: Any, page_text: str) -> bool:
    text = " ".join(page_text.lower().split())
    if key == "deadline":
        return value in parse_dates(page_text)
    phrases = (_DEGREE_PHRASES if key == "degree_level" else _FUNDING_PHRASES).get(value, ())
    return any(phrase in text for phrase in phrases)


def split_changes(
    stored: _StoredLike, raw: Mapping[str, Any], *, protected: frozenset[str] = frozenset(), page_text: str | None = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    """`(changes, ungrounded)`: the monitored fields that differ from `stored`, split by whether the page text states the new
    value. Without `page_text` nothing is checked and every change is grounded. `protected` (004 FR-VERIFY-10) names the
    fields whose stored value came from an official-page confirmation: a listing value for one never counts at all."""
    changes: dict[str, Any] = {}
    ungrounded: dict[str, Any] = {}
    for key, value in extract_monitored_values(raw).items():
        if key in protected or getattr(stored, key) == value:
            continue
        if page_text is None or _grounded(key, value, page_text):
            changes[key] = value
        else:
            ungrounded[key] = value
    return changes, ungrounded


def diff_listing_fields(
    stored: _StoredLike, raw: Mapping[str, Any], *, protected: frozenset[str] = frozenset(), page_text: str | None = None
) -> dict[str, Any]:
    """`{field: new_value}` for every monitored field the candidate states and
    whose value differs from `stored`. Empty dict means "unchanged". `protected` names the fields a listing may not change
    (stored value confirmed on the official page); with `page_text` a change the page does not state is not reported."""
    return split_changes(stored, raw, protected=protected, page_text=page_text)[0]
