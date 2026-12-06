"""One shared name key (004 FR-DATA-4, audit S-04).

`name_key` is the single place a scholarship name is normalised for comparison: Unicode-compatibility folded (NFKD, so
full-width letters match), diacritics removed, case folded, every character that is not a letter or a digit treated as a
separator, runs of separators collapsed. `scholarship_repo.find_by_name`, the monitor's `_normalized_name` and `dedup` all use
it, so the three can never disagree about whether two names are the same. A name with no letter or digit has an empty key,
which never matches anything."""

import unicodedata

# Letters that carry no combining mark in Unicode, so NFKD leaves them alone.
_TRANSLITERATE = str.maketrans({"ı": "i", "ø": "o", "ł": "l", "đ": "d", "æ": "ae", "œ": "oe"})

__all__ = ["name_key"]


def name_key(name: str | None) -> str:
    if not name:
        return ""
    folded = unicodedata.normalize("NFKD", name)
    stripped = "".join(ch for ch in folded if not unicodedata.combining(ch))
    cleaned = "".join(ch if ch.isalnum() else " " for ch in stripped.casefold().translate(_TRANSLITERATE))
    return " ".join(cleaned.split())
