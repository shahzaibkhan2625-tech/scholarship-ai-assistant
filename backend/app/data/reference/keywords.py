"""Per-language keyword tables for deterministic page rules (006 FR-PAGES-1, FR-LANG-3; research R-1; plan P-1, P-19).

English now; other languages are added to the same structures in a later batch. Every entry is a regular-expression
fragment matched at the START of a word on lower-cased text ("form" matches "forms", never "information")."""

__all__ = ["DEADLINE_PHRASES", "PAGE_ROLES", "ROLE_KEYWORDS"]

# The roles of a sibling page, in the order they are fetched (decision P-3). A link with none of them is not fetched.
PAGE_ROLES = ("eligibility", "apply", "funding", "documents")

_EN_ELIGIBILITY = ("eligib", "criteria", "requirement")
_EN_APPLY = ("apply", "application", "procedure", "selection", "how to")
_EN_FUNDING = ("financial", "benefit", "funding", "stipend")
_EN_DOCUMENTS = ("download", "document", r"forms?\b", "terms")

# language -> role -> (words looked for in the URL's last segment, words looked for in the anchor text)
ROLE_KEYWORDS: dict[str, dict[str, tuple[tuple[str, ...], tuple[str, ...]]]] = {
    "en": {
        "eligibility": (_EN_ELIGIBILITY, _EN_ELIGIBILITY),
        "apply": (_EN_APPLY, _EN_APPLY),
        "funding": (_EN_FUNDING, _EN_FUNDING),
        "documents": (_EN_DOCUMENTS, _EN_DOCUMENTS),
    }
}

# language -> phrases that mark a sentence as stating an application deadline (plan P-19). A date in any other sentence
# is not read as a deadline.
DEADLINE_PHRASES: dict[str, tuple[str, ...]] = {
    "en": ("deadline", "last date", "closing date", "apply by", "applications close", "application closes"),
}
