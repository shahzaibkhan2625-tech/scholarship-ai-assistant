"""RAG embedding pipeline: loaders -> chunk -> embed -> upsert into Qdrant.
Used by url_match (T049) to make a fetched official page retrievable for
Q&A grounding (US3)."""

import logging
import uuid
from datetime import datetime, timezone

from app.core.config import settings
from app.data.vectors.qdrant_client import delete_other_generations, upsert_chunks
from app.rag.chunk import chunk_text, section_type
from app.rag.loaders import LoadedDocument, load_html
from app.tools.embed import embed_documents


logger = logging.getLogger(__name__)


def ingest_html_page(
    html: str, *, source_url: str, scholarship_id: str, degree_level: str | None = None, country: str | None = None
) -> int:
    """Loads, chunks, embeds, and stores one fetched page. Returns the number
    of chunks stored. `degree_level` and `country` (the single host-country code, or None) are the metadata of the stored
    record, written into every chunk payload (004 FR-INDEX-3)."""
    document = load_html(html, source_url=source_url, scholarship_id=scholarship_id)
    return ingest_document(document, degree_level=degree_level, country=country)


def _embed_in_batches(chunks: list[str]) -> list[list[float]]:
    """One provider call per at most `EMBED_BATCH_MAX` texts, each counted by the gate under the class of the caller."""
    limit = max(1, settings.embed_batch_max)
    vectors: list[list[float]] = []
    for start in range(0, len(chunks), limit):
        vectors.extend(embed_documents(chunks[start : start + limit]))
    return vectors


def ingest_document(document: LoadedDocument, *, degree_level: str | None = None, country: str | None = None) -> int:
    """004 FR-INDEX-2: the order is embed, upsert all the new points, then delete the points of the page that belong to any
    other generation. A failure at the embed or the upsert raises before anything is deleted, so the page keeps its old
    chunks; a failure at the delete is logged (type only) and leaves the old and the new chunks side by side until the next
    ingest."""
    chunks = chunk_text(document.text)
    if not chunks:
        return 0

    vectors = _embed_in_batches(chunks)
    now = datetime.now(timezone.utc).isoformat()
    generation = uuid.uuid4().hex
    payloads = [
        {
            "scholarship_id": document.scholarship_id,
            "source_url": document.source_url,
            "text": chunk,
            "retrieved_at": now,
            "ingested_at": now,
            "generation": generation,
            "section_type": section_type(chunk),
            "degree_level": degree_level,
            "country": country,
        }
        for chunk in chunks
    ]
    upsert_chunks(payloads, vectors)
    try:
        delete_other_generations(document.scholarship_id, document.source_url, generation)
    except Exception as exc:  # noqa: BLE001 - the new chunks are stored; only the clean-up failed
        logger.warning("replacing the chunks of a page left the old ones in place (%s); the next ingest repairs it", type(exc).__name__)
    return len(chunks)
