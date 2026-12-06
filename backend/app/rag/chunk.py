"""Deterministic word-window chunker for RAG ingestion. No LLM involved."""

DEFAULT_CHUNK_SIZE_WORDS = 200

# 004 FR-INDEX-3 (research R-11): the section a chunk belongs to, from a closed keyword table, first match wins on the
# lower-cased chunk text, default `other`. Deterministic; no model. The order is the precedence.
SECTION_TYPES = ("eligibility", "funding", "dates", "application", "about", "other")
_SECTION_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("eligibility", ("eligib", "requirement", "who can apply", "criteria")),
    ("funding", ("tuition", "stipend", "allowance", "fully funded", "covers")),
    ("dates", ("deadline", "apply by", "closing date", "intake")),
    ("application", ("how to apply", "application form", "documents required")),
    ("about", ("about", "overview", "programme")),
)


def section_type(chunk: str) -> str:
    text = (chunk or "").lower()
    for name, keywords in _SECTION_KEYWORDS:
        if any(keyword in text for keyword in keywords):
            return name
    return "other"
DEFAULT_OVERLAP_WORDS = 40


def chunk_text(
    text: str,
    *,
    chunk_size_words: int = DEFAULT_CHUNK_SIZE_WORDS,
    overlap_words: int = DEFAULT_OVERLAP_WORDS,
) -> list[str]:
    if chunk_size_words <= 0:
        raise ValueError("chunk_size_words must be positive")
    if overlap_words < 0 or overlap_words >= chunk_size_words:
        raise ValueError("overlap_words must be >= 0 and smaller than chunk_size_words")

    words = text.split()
    if not words:
        return []

    chunks: list[str] = []
    start = 0
    step = chunk_size_words - overlap_words
    while start < len(words):
        chunk_words = words[start : start + chunk_size_words]
        chunks.append(" ".join(chunk_words))
        if start + chunk_size_words >= len(words):
            break
        start += step
    return chunks
