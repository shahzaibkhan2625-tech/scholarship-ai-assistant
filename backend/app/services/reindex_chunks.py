"""`reindex_chunks` operator command (004 FR-INDEX-4, research R-14): `python -m app.services.reindex_chunks [--apply]`.

Brings the points stored before feature 004 (random ids, one copy per ingest, no `generation`, no metadata) into the new shape
WITHOUT re-embedding anything: the vectors are fine, the payloads and the ids are what is wrong. Only payload and delete
operations are made; it makes no embedding request and no generation request (it never imports the provider client).

DRY-RUN IS THE DEFAULT and changes nothing. It prints counts only (points, pages, older points to delete, points without a
generation, points without metadata): no names, no URLs, no text. `--apply`:

1. keeps, for each (scholarship_id, source_url), the points of the newest `retrieved_at` (one ingest writes one timestamp) and
   deletes the older ones;
2. adds to the points that lack them `degree_level` and `country` (taken from the stored record: the single code, or null when
   the record is unknown here or has no single code), `section_type` (the deterministic keyword table) and, for the points that
   have none, one fresh `generation` token per page.

A second run finds nothing to do and changes nothing."""

import argparse
import uuid
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

from app.data.vectors.qdrant_client import (
    GENERATION_PAYLOAD_FIELD,
    SCHOLARSHIP_CHUNKS_COLLECTION,
)
from app.models.scholarship import Scholarship
from app.rag.chunk import section_type

__all__ = ["IndexReport", "main", "run"]

_METADATA_KEYS = ("degree_level", "country", "section_type")
_PAGE = 256


@dataclass
class IndexReport:
    points: int = 0
    pages: int = 0
    older: int = 0  # points of an older ingest of a page that has a newer one
    without_generation: int = 0
    without_metadata: int = 0
    deleted: int = 0
    updated: int = 0
    stale_ids: list[str] = field(default_factory=list)


def _scroll(client) -> Iterator[tuple[str, dict]]:
    offset = None
    while True:
        records, offset = client.scroll(
            collection_name=SCHOLARSHIP_CHUNKS_COLLECTION, limit=_PAGE, offset=offset, with_payload=True, with_vectors=False
        )
        for record in records:
            yield str(record.id), dict(record.payload or {})
        if offset is None:
            return


def _record_metadata(db, scholarship_id: str) -> tuple[str | None, str | None]:
    try:
        record = db.get(Scholarship, uuid.UUID(scholarship_id))
    except (ValueError, TypeError):
        return None, None
    if record is None:
        return None, None
    return (record.degree_level.value if record.degree_level else None), record.country


def run(db, client, *, apply: bool) -> IndexReport:
    report = IndexReport()
    if not client.collection_exists(SCHOLARSHIP_CHUNKS_COLLECTION):
        return report
    pages: dict[tuple[str, str], list[tuple[str, dict]]] = defaultdict(list)
    for point_id, payload in _scroll(client):
        report.points += 1
        pages[(str(payload.get("scholarship_id")), str(payload.get("source_url")))].append((point_id, payload))
    report.pages = len(pages)

    keep: dict[tuple[str, str], list[tuple[str, dict]]] = {}
    for key, points in pages.items():
        newest = max(str(p.get("retrieved_at") or "") for _, p in points)
        keep[key] = [(pid, p) for pid, p in points if str(p.get("retrieved_at") or "") == newest]
        report.stale_ids.extend(pid for pid, p in points if str(p.get("retrieved_at") or "") != newest)
    report.older = len(report.stale_ids)
    for points in pages.values():
        for _, payload in points:
            report.without_generation += 0 if payload.get(GENERATION_PAYLOAD_FIELD) else 1
            report.without_metadata += 0 if all(k in payload for k in _METADATA_KEYS) else 1
    if not apply:
        return report

    if report.stale_ids:
        client.delete(collection_name=SCHOLARSHIP_CHUNKS_COLLECTION, points_selector=report.stale_ids)
        report.deleted = len(report.stale_ids)
    for (scholarship_id, _url), points in keep.items():
        degree_level, country = _record_metadata(db, scholarship_id)
        generation = uuid.uuid4().hex  # one fresh token for the points of this page that have none
        for point_id, payload in points:
            wanted: dict = {}
            if not all(k in payload for k in _METADATA_KEYS):
                wanted.update(
                    degree_level=payload.get("degree_level", degree_level), country=payload.get("country", country),
                    section_type=payload.get("section_type") or section_type(str(payload.get("text") or "")),
                )
            if not payload.get(GENERATION_PAYLOAD_FIELD):
                wanted[GENERATION_PAYLOAD_FIELD] = generation
            if wanted:
                client.set_payload(collection_name=SCHOLARSHIP_CHUNKS_COLLECTION, payload=wanted, points=[point_id])
                report.updated += 1
    return report


def _print(report: IndexReport, *, apply: bool) -> None:
    print("mode: apply" if apply else "mode: dry-run (nothing written)")
    print(f"points: {report.points}")
    print(f"pages: {report.pages}")
    print(f"older points to delete: {report.older}")
    print(f"points without generation: {report.without_generation}")
    print(f"points without metadata: {report.without_metadata}")
    if apply:
        print(f"points deleted: {report.deleted}")
        print(f"points updated: {report.updated}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bring stored vector points into the 004 shape. Dry-run unless --apply is given.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="delete older copies and add the metadata (the default is a dry-run)")
    mode.add_argument("--dry-run", action="store_true", help="report only (the default)")
    args = parser.parse_args(argv)
    from app.data.repositories.db import SessionLocal
    from app.data.vectors import qdrant_client

    with SessionLocal() as session:
        report = run(session, qdrant_client.get_qdrant_client(), apply=args.apply)
    _print(report, apply=args.apply)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
