"""Qdrant Cloud client wrapper. Qdrant is retrieval knowledge only — never the
source of truth for fresh, time-sensitive facts (constitution: fresh facts
live in Postgres and are re-verified live against the official source when
stale).
"""

import uuid

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    VectorParams,
)

from app.core.config import settings
from app.core.llm import EMBEDDING_DIMENSIONS

SCHOLARSHIP_CHUNKS_COLLECTION = "scholarship_chunks"

# Default timeout (seconds) for all client calls except the bulk chunk-upsert
# below, which needs more headroom (see UPSERT_TIMEOUT_SECONDS). Qdrant's
# client defaults to httpx's ~5s timeout when unset, which is too tight even
# for interactive calls against a free-tier cluster.
DEFAULT_TIMEOUT_SECONDS = 30
# Bulk chunk-upsert during RAG ingestion is the slow path: a freshly-resumed
# free-tier Qdrant Cloud cluster can take tens of seconds to wake up, on top
# of the write itself. 60s covers that without being unbounded.
UPSERT_TIMEOUT_SECONDS = 60

SCHOLARSHIP_ID_PAYLOAD_FIELD = "scholarship_id"
# 004 FR-INDEX-2: the replace-on-re-ingest delete filters on these two as well, so they are indexed like `scholarship_id`.
SOURCE_URL_PAYLOAD_FIELD = "source_url"
GENERATION_PAYLOAD_FIELD = "generation"
_KEYWORD_INDEXES = (SCHOLARSHIP_ID_PAYLOAD_FIELD, SOURCE_URL_PAYLOAD_FIELD, GENERATION_PAYLOAD_FIELD)

_client: QdrantClient | None = None


class VectorStoreNotConfiguredError(RuntimeError):
    """Raised when QDRANT_URL/QDRANT_API_KEY are not set."""


def get_qdrant_client() -> QdrantClient:
    global _client
    if _client is None:
        if not settings.qdrant_url or not settings.qdrant_api_key:
            raise VectorStoreNotConfiguredError("QDRANT_URL/QDRANT_API_KEY are not configured")
        _client = QdrantClient(
            url=settings.qdrant_url, api_key=settings.qdrant_api_key, timeout=DEFAULT_TIMEOUT_SECONDS
        )
    return _client


def ensure_collection(collection_name: str = SCHOLARSHIP_CHUNKS_COLLECTION) -> None:
    """Idempotent: safe to call every time (it already is, from
    `upsert_chunks`). Self-heals collections created before the
    `scholarship_id` payload index existed, not just newly-created ones —
    `query_points`'s filter on that field 400s without it."""
    client = get_qdrant_client()
    if not client.collection_exists(collection_name):
        client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=EMBEDDING_DIMENSIONS, distance=Distance.COSINE),
        )

    existing_schema = client.get_collection(collection_name).payload_schema
    for field_name in _KEYWORD_INDEXES:  # each one self-heals on a collection created before it existed
        if field_name not in existing_schema:
            client.create_payload_index(
                collection_name=collection_name,
                field_name=field_name,
                field_schema=PayloadSchemaType.KEYWORD,
            )


def upsert_chunks(
    chunks: list[dict],
    vectors: list[list[float]],
    collection_name: str = SCHOLARSHIP_CHUNKS_COLLECTION,
) -> list[str]:
    """Each entry in `chunks` is a payload dict (must include `scholarship_id`,
    `text`, `source_url`); `vectors` is the parallel list of embeddings."""
    ensure_collection(collection_name)
    client = get_qdrant_client()
    ids = [str(uuid.uuid4()) for _ in chunks]
    points = [
        PointStruct(id=point_id, vector=vector, payload=payload)
        for point_id, vector, payload in zip(ids, vectors, chunks, strict=True)
    ]
    client.upsert(collection_name=collection_name, points=points, timeout=UPSERT_TIMEOUT_SECONDS)
    return ids


def delete_other_generations(
    scholarship_id: str, source_url: str, generation: str, collection_name: str = SCHOLARSHIP_CHUNKS_COLLECTION
) -> None:
    """004 FR-INDEX-2: delete the points of one page of one record whose generation is not `generation` (the points an
    ingest has just replaced; a point from before 004, with no generation, is not equal to it and goes too). Called only after
    the new points were upserted, so a failure earlier never deletes anything."""
    client = get_qdrant_client()
    client.delete(
        collection_name=collection_name,
        points_selector=FilterSelector(
            filter=Filter(
                must=[
                    FieldCondition(key=SCHOLARSHIP_ID_PAYLOAD_FIELD, match=MatchValue(value=scholarship_id)),
                    FieldCondition(key=SOURCE_URL_PAYLOAD_FIELD, match=MatchValue(value=source_url)),
                ],
                must_not=[FieldCondition(key=GENERATION_PAYLOAD_FIELD, match=MatchValue(value=generation))],
            )
        ),
    )


def search_chunks(
    query_vector: list[float],
    scholarship_id: str,
    top_k: int = 5,
    collection_name: str = SCHOLARSHIP_CHUNKS_COLLECTION,
) -> list[dict]:
    client = get_qdrant_client()
    if not client.collection_exists(collection_name):
        return []
    results = client.query_points(
        collection_name=collection_name,
        query=query_vector,
        query_filter=Filter(
            must=[FieldCondition(key="scholarship_id", match=MatchValue(value=scholarship_id))]
        ),
        limit=top_k,
    ).points
    return [{"score": r.score, **(r.payload or {})} for r in results]
