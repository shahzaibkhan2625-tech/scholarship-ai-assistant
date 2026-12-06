"""`reindex_chunks` operator command (004 FR-INDEX-4, research R-14): `python -m app.services.reindex_chunks [--apply]`.

Brings the points stored before feature 004 (random ids, one copy per ingest, no `generation`, no metadata) into the new shape
WITHOUT re-embedding anything: the vectors are fine, the payloads and the ids are what is wrong. Only payload and delete
operations are made; it makes no embedding request and no generation request (it never imports the provider client).

DRY-RUN IS THE DEFAULT and changes nothing. It prints counts only (points, pages, older points to delete, points without a
generation, points without metadata, orphan points): no names, no URLs, no text. `--apply`:

1. deletes ORPHAN points: a point whose `scholarship_id` is not a valid UUID or whose scholarship row does not exist (found in
   production on 2026-12-07). Their record is gone, so no query can ever retrieve them and their metadata can never be filled;
2. keeps, for each (scholarship_id, source_url), the points of the newest `retrieved_at` (one ingest writes one timestamp) and
   deletes the older ones;
3. adds to the kept points that lack them `section_type` (the deterministic keyword table), `degree_level` and `country` (taken
   from the stored record) and, for the points that have none, one fresh `generation` token per page.

A value that is unknown is stored as an ABSENT key, never as `None`: real Qdrant does not keep None-valued payload keys
(observed 2026-12-07), so a key missing because the record leaves that field null is not "missing metadata". A point that
needs nothing gets no call, so a second run finds nothing to do and makes no Qdrant call at all."""

import argparse
import uuid
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

from sqlalchemy import select

from app.data.vectors.qdrant_client import (
    GENERATION_PAYLOAD_FIELD,
    SCHOLARSHIP_CHUNKS_COLLECTION,
)
from app.models.scholarship import Scholarship
from app.rag.chunk import section_type

__all__ = ["IndexReport", "main", "run"]

_PAGE = 256


@dataclass
class IndexReport:
    points: int = 0
    pages: int = 0
    older: int = 0  # points of an older ingest of a page that has a newer one (orphans excluded)
    without_generation: int = 0
    without_metadata: int = 0  # non-orphan points that lack a metadata key their record has a value for
    deleted: int = 0
    updated: int = 0
    stale_ids: list[str] = field(default_factory=list)
    orphan_ids: list[str] = field(default_factory=list)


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


def _valid_uuid(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


def _stored_records(db, scholarship_ids: set[str]) -> dict[str, tuple[str | None, str | None]]:
    """`{scholarship_id: (degree_level, country)}` for the ids that are valid UUIDs of a stored scholarship (one query)."""
    valid = [u for sid in scholarship_ids if (u := _valid_uuid(sid)) is not None]
    if not valid:
        return {}
    rows = db.execute(select(Scholarship.id, Scholarship.degree_level, Scholarship.country).where(Scholarship.id.in_(valid))).all()
    return {str(row_id): ((level.value if level else None), country) for row_id, level, country in rows}


def _wanted_metadata(payload: dict, record: tuple[str | None, str | None]) -> dict:
    """The non-None metadata a kept point still lacks; never a None value."""
    degree_level, country = record
    wanted: dict = {}
    if not payload.get("section_type"):
        wanted["section_type"] = section_type(str(payload.get("text") or ""))
    if degree_level is not None and "degree_level" not in payload:
        wanted["degree_level"] = degree_level
    if country is not None and "country" not in payload:
        wanted["country"] = country
    return wanted


def run(db, client, *, apply: bool) -> IndexReport:
    report = IndexReport()
    if not client.collection_exists(SCHOLARSHIP_CHUNKS_COLLECTION):
        return report
    points = list(_scroll(client))
    report.points = len(points)
    records = _stored_records(db, {str(p.get("scholarship_id")) for _, p in points})
    records_by_key = {str(_valid_uuid(k)): v for k, v in records.items()}  # the canonical text form of each stored id

    pages: dict[tuple[str, str], list[tuple[str, dict]]] = defaultdict(list)
    for point_id, payload in points:
        scholarship_id = str(_valid_uuid(str(payload.get("scholarship_id"))))
        if scholarship_id not in records_by_key:
            report.orphan_ids.append(point_id)  # not a valid UUID, or its scholarship row does not exist
        else:
            pages[(scholarship_id, str(payload.get("source_url")))].append((point_id, payload))
        report.without_generation += 0 if payload.get(GENERATION_PAYLOAD_FIELD) else 1
    report.pages = len({(str(p.get("scholarship_id")), str(p.get("source_url"))) for _, p in points})

    keep: dict[tuple[str, str], list[tuple[str, dict]]] = {}
    for key, page_points in pages.items():
        newest = max(str(p.get("retrieved_at") or "") for _, p in page_points)
        keep[key] = [(pid, p) for pid, p in page_points if str(p.get("retrieved_at") or "") == newest]
        report.stale_ids.extend(pid for pid, p in page_points if str(p.get("retrieved_at") or "") != newest)
        for _, payload in page_points:
            report.without_metadata += 1 if _wanted_metadata(payload, records_by_key[key[0]]) else 0
    report.older = len(report.stale_ids)
    if not apply:
        return report

    doomed = [*report.stale_ids, *report.orphan_ids]
    if doomed:
        client.delete(collection_name=SCHOLARSHIP_CHUNKS_COLLECTION, points_selector=doomed)
        report.deleted = len(doomed)
    for (scholarship_id, _url), page_points in keep.items():
        generation = uuid.uuid4().hex  # one fresh token for the points of this page that have none
        for point_id, payload in page_points:
            wanted = _wanted_metadata(payload, records_by_key[scholarship_id])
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
    print(f"orphan points: {len(report.orphan_ids)}")
    if apply:
        print(f"points deleted: {report.deleted}")
        print(f"points updated: {report.updated}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bring stored vector points into the 004 shape. Dry-run unless --apply is given.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="delete orphans and older copies and add the metadata (the default is a dry-run)")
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
