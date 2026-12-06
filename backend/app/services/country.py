"""Country normalisation (004 FR-DATA-1, decision R-4, SC-011). Deterministic: no model call, no database.

`scholarships.country` means the HOST / STUDY country. A value from a listing, a pasted URL or the confirmation step is split
on commas and each part mapped to an ISO 3166-1 alpha-2 code through `data.reference.countries`. The list is stored as the
`countries` field (`inferred` from a listing, `known` only when the caller says the confirmation step grounded it); the
single column is set only when exactly ONE code results, otherwise it is None. A group or region name ("Commonwealth
countries", "Central Asia") and any part that is not a country are kept raw in `country_groups` (`conditional` when any part
is a group, otherwise `unknown`) and are never expanded into member countries (that is feature 005's alias work).
Legacy pre-004 values never pass through this function; the migration copies them verbatim to `country_raw`."""

import re
from dataclasses import dataclass, field

from app.data.reference.countries import lookup_alias

__all__ = ["CountryResult", "country_parts", "normalize_country_value"]

_GROUP_WORDS = re.compile(
    r"\b(countries|nations|states|region|regions|area|areas|union|commonwealth|oic|asean|saarc|eu|european|asia|africa|europe|"
    r"america|americas|oceania|caribbean|pacific|middle east|gulf|developing|developed|least developed|members?)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CountryResult:
    codes: list[str] = field(default_factory=list)
    value_status: str = "inferred"  # `known` only when the caller grounded the value
    groups: list[str] = field(default_factory=list)  # raw group names and unrecognised parts, in order of appearance
    groups_status: str | None = None  # conditional (any group) | unknown (only unrecognised parts) | None (nothing)

    @property
    def column(self) -> str | None:
        """The single `scholarships.country` value: a code only when exactly one code results."""
        return self.codes[0] if len(self.codes) == 1 else None

    @property
    def is_empty(self) -> bool:
        return not self.codes and not self.groups


def country_parts(raw) -> list[str]:
    """The comma-separated parts of a raw country value (a string or a list of strings), trimmed, empty parts dropped."""
    return _parts(raw)


def _parts(raw) -> list[str]:
    if raw is None:
        return []
    items = raw if isinstance(raw, (list, tuple)) else [raw]
    parts: list[str] = []
    for item in items:
        parts.extend(p.strip() for p in str(item).split(",") if p and p.strip())
    return parts


def normalize_country_value(raw, *, grounded: bool = False) -> CountryResult:
    codes: list[str] = []
    groups: list[str] = []
    any_group = False
    for part in _parts(raw):
        code = lookup_alias(part)
        if code is not None:
            if code not in codes:
                codes.append(code)
            continue
        if part not in groups:
            groups.append(part)
        if _GROUP_WORDS.search(part):
            any_group = True
    status = None if not groups else ("conditional" if any_group else "unknown")
    return CountryResult(codes=codes, value_status="known" if grounded else "inferred", groups=groups, groups_status=status)
