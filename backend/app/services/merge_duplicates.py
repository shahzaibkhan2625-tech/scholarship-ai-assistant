"""`merge_duplicates` operator command (004 FR-DATA-4, research R-08): `python -m app.services.merge_duplicates [--apply]`.

DRY-RUN IS THE DEFAULT and changes nothing (not even Qdrant is touched); `--apply` merges. Output is counts only: no names, no
URLs, no secrets.

Groups are records that are the same scholarship by the dedup key (`services/dedup.py`: the shared name key, then the provider
when both records carry one, otherwise the same source). The survivor of a group is the record with the most known values,
then the oldest `retrieved_at`, then the smallest id. In one transaction per loser:

- `requirements` and `scholarship_fields` move to the survivor unless the survivor already has that key; a survivor's value
  that is not known adopts the loser's known value; a known value is never replaced by an unknown one;
- `funding_details` (one per record) keeps the survivor's when known, else adopts the loser's;
- unknown scalar columns of the survivor adopt the loser's known ones; known ones are never touched;
- `scholarship_sources`, `matches`, `alerts` and `applications` are re-pointed (history kept);
- the loser's `classify_pending` and `record_confirmation` rows are deleted (the survivor's own rows stand);
- a `scholarship_merges` row is written and the loser is deleted.

After the commit, Qdrant points of every merged-away record are re-pointed with `set_payload` by filter (no embeddings, no
model call) and the row is flagged `qdrant_repointed`. A failure leaves the flag false and the next run repairs it, so a second
`--apply` with nothing left to merge changes nothing."""

import argparse
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.names import name_key
from app.models.alert import Alert
from app.models.application import Application
from app.models.classify_pending import ClassifyPending
from app.models.funding import FundingDetails
from app.models.match import Match
from app.models.merges import ScholarshipMerge
from app.models.record_confirmation import RecordConfirmation
from app.models.requirement import Requirement
from app.models.scholarship import FundingStatus, Scholarship, ScholarshipField
from app.models.source import ScholarshipSource
from app.services.dedup import DedupCandidate, _deterministic_match

logger = logging.getLogger(__name__)

__all__ = ["MergeReport", "find_groups", "main", "run"]

_ADOPTABLE_COLUMNS = (
    "provider", "country", "university_id", "program_id", "field", "degree_level", "intake", "application_fee",
    "application_method", "application_procedure", "official_application_url", "opening_date", "deadline", "closing_status",
    "conditions", "exceptions", "notes",
)
_NOT_COPIED = {"id", "scholarship_id"}


@dataclass
class MergeReport:
    groups: int = 0
    losers: int = 0
    repointed: dict[str, int] = field(default_factory=lambda: {"sources": 0, "matches": 0, "alerts": 0, "applications": 0})
    qdrant_repointed: int = 0
    qdrant_pending: int = 0


def _qdrant_client():
    from app.data.vectors.qdrant_client import get_qdrant_client

    return get_qdrant_client()


# -- groups ---------------------------------------------------------------------------------------------------------------


def find_groups(db: Session) -> list[list[Scholarship]]:
    """Groups of two or more records that are the same scholarship by the dedup key."""
    records = list(db.execute(select(Scholarship)).scalars())
    by_key: dict[str, list[Scholarship]] = {}
    for record in records:
        key = name_key(record.name)
        if key:
            by_key.setdefault(key, []).append(record)
    candidates_pool = {key: rows for key, rows in by_key.items() if len(rows) > 1}
    if not candidates_pool:
        return []
    sources: dict[uuid.UUID, set[str]] = {}
    for scholarship_id, source_id in db.execute(select(ScholarshipSource.scholarship_id, ScholarshipSource.source_id)).all():
        sources.setdefault(scholarship_id, set()).add(str(source_id))
    universities = {
        f.scholarship_id: f.value
        for f in db.execute(select(ScholarshipField).where(ScholarshipField.key == "university")).scalars()
        if isinstance(f.value, str)
    }

    def candidate(record: Scholarship) -> DedupCandidate:
        return DedupCandidate(
            id=str(record.id), name=record.name, university=universities.get(record.id), intake=record.intake,
            provider=record.provider, source_ids=frozenset(sources.get(record.id, ())),
        )

    groups: list[list[Scholarship]] = []
    for rows in candidates_pool.values():
        parent = list(range(len(rows)))

        def root(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        cands = [candidate(r) for r in rows]
        for i in range(len(rows)):
            for j in range(i + 1, len(rows)):
                if _deterministic_match(cands[i], cands[j]) is not None:
                    parent[root(j)] = root(i)
        clusters: dict[int, list[Scholarship]] = {}
        for i, row in enumerate(rows):
            clusters.setdefault(root(i), []).append(row)
        groups.extend(cluster for cluster in clusters.values() if len(cluster) > 1)
    return groups


def _known_values(db: Session, record: Scholarship) -> int:
    columns = sum(1 for name in _ADOPTABLE_COLUMNS if getattr(record, name) is not None)
    columns += 1 if record.funding_status != FundingStatus.UNKNOWN else 0
    fields = db.execute(
        select(func.count()).select_from(ScholarshipField).where(
            ScholarshipField.scholarship_id == record.id, ScholarshipField.value_status == "known", ScholarshipField.value.is_not(None),
            ~ScholarshipField.key.like("\\_%", escape="\\"),
        )
    ).scalar_one()
    requirements = db.execute(
        select(func.count()).select_from(Requirement).where(Requirement.scholarship_id == record.id, Requirement.value_status == "known")
    ).scalar_one()
    funding = db.execute(
        select(func.count()).select_from(FundingDetails).where(FundingDetails.scholarship_id == record.id, FundingDetails.value_status == "known")
    ).scalar_one()
    return columns + fields + requirements + funding


def _choose_survivor(db: Session, group: list[Scholarship]) -> Scholarship:
    return min(group, key=lambda r: (-_known_values(db, r), r.retrieved_at, str(r.id)))


# -- one merge ------------------------------------------------------------------------------------------------------------


def _copy_columns(source, target) -> None:
    for column in source.__table__.columns:
        if column.name not in _NOT_COPIED and not column.primary_key:
            setattr(target, column.name, getattr(source, column.name))


def _merge_keyed_rows(db: Session, model, survivor: Scholarship, loser: Scholarship) -> None:
    """Requirements and fields, by key: the survivor's row stands unless it is not known and the loser's is."""
    mine = {row.key: row for row in db.execute(select(model).where(model.scholarship_id == survivor.id)).scalars()}
    for row in db.execute(select(model).where(model.scholarship_id == loser.id)).scalars().all():
        existing = mine.get(row.key)
        if existing is None:
            row.scholarship_id = survivor.id
            mine[row.key] = row
        else:
            if existing.value_status != "known" and row.value_status == "known":
                _copy_columns(row, existing)
            db.delete(row)


def _merge_funding(db: Session, survivor: Scholarship, loser: Scholarship) -> None:
    mine = db.execute(select(FundingDetails).where(FundingDetails.scholarship_id == survivor.id)).scalars().first()
    theirs = db.execute(select(FundingDetails).where(FundingDetails.scholarship_id == loser.id)).scalars().first()
    if theirs is None:
        return
    if mine is None:
        theirs.scholarship_id = survivor.id
        return
    if mine.value_status != "known" and theirs.value_status == "known":
        _copy_columns(theirs, mine)
    db.delete(theirs)


def _merge_one(db: Session, survivor: Scholarship, loser: Scholarship, report: MergeReport) -> None:
    for name in _ADOPTABLE_COLUMNS:
        if getattr(survivor, name) is None and getattr(loser, name) is not None:
            setattr(survivor, name, getattr(loser, name))
    if survivor.funding_status == FundingStatus.UNKNOWN and loser.funding_status != FundingStatus.UNKNOWN:
        survivor.funding_status = loser.funding_status
    _merge_keyed_rows(db, Requirement, survivor, loser)
    _merge_keyed_rows(db, ScholarshipField, survivor, loser)
    _merge_funding(db, survivor, loser)
    db.flush()
    for label, model in (("sources", ScholarshipSource), ("matches", Match), ("alerts", Alert), ("applications", Application)):
        result = db.execute(update(model).where(model.scholarship_id == loser.id).values(scholarship_id=survivor.id))
        report.repointed[label] += result.rowcount or 0
    db.execute(delete(ClassifyPending).where(ClassifyPending.scholarship_id == loser.id))
    db.execute(delete(RecordConfirmation).where(RecordConfirmation.scholarship_id == loser.id))
    db.add(ScholarshipMerge(loser_id=loser.id, survivor_id=survivor.id, qdrant_repointed=False))
    db.flush()
    db.expire(loser)
    db.delete(loser)
    db.commit()
    report.losers += 1


# -- qdrant ---------------------------------------------------------------------------------------------------------------


def _repoint_qdrant(db: Session, report: MergeReport) -> None:
    pending = list(db.execute(select(ScholarshipMerge).where(ScholarshipMerge.qdrant_repointed.is_(False))).scalars())
    if not pending:
        return
    from qdrant_client.models import FieldCondition, Filter, MatchValue

    from app.data.vectors.qdrant_client import SCHOLARSHIP_CHUNKS_COLLECTION, SCHOLARSHIP_ID_PAYLOAD_FIELD

    try:
        client = _qdrant_client()
    except Exception as exc:  # noqa: BLE001 - not configured or unreachable: the rows stay pending for the next run
        logger.warning("merge: Qdrant unavailable (%s); %d re-point(s) left pending", type(exc).__name__, len(pending))
        report.qdrant_pending += len(pending)
        return
    for merge in pending:
        try:
            client.set_payload(
                collection_name=SCHOLARSHIP_CHUNKS_COLLECTION,
                payload={SCHOLARSHIP_ID_PAYLOAD_FIELD: str(merge.survivor_id)},
                points=Filter(must=[FieldCondition(key=SCHOLARSHIP_ID_PAYLOAD_FIELD, match=MatchValue(value=str(merge.loser_id)))]),
            )
        except Exception as exc:  # noqa: BLE001 - repaired by the next run
            logger.warning("merge: Qdrant re-point failed (%s)", type(exc).__name__)
            report.qdrant_pending += 1
            continue
        merge.qdrant_repointed = True
        db.commit()
        report.qdrant_repointed += 1


# -- the command ----------------------------------------------------------------------------------------------------------


def run(db: Session, *, apply: bool) -> MergeReport:
    report = MergeReport()
    groups = find_groups(db)
    report.groups = len(groups)
    for group in groups:
        survivor = _choose_survivor(db, group)
        losers = [r for r in group if r.id != survivor.id]
        if not apply:
            report.losers += len(losers)
            for loser in losers:
                for label, model in (("sources", ScholarshipSource), ("matches", Match), ("alerts", Alert), ("applications", Application)):
                    report.repointed[label] += db.execute(
                        select(func.count()).select_from(model).where(model.scholarship_id == loser.id)
                    ).scalar_one()
            continue
        for loser in losers:
            _merge_one(db, survivor, loser, report)
    if apply:
        _repoint_qdrant(db, report)
    else:
        report.qdrant_pending = db.execute(
            select(func.count()).select_from(ScholarshipMerge).where(ScholarshipMerge.qdrant_repointed.is_(False))
        ).scalar_one()
    return report


def _print(report: MergeReport, *, apply: bool) -> None:
    print("mode: apply" if apply else "mode: dry-run (nothing written)")
    print(f"groups: {report.groups}")
    if report.groups == 0:
        print("nothing to merge")
    else:
        print(f"records {'merged' if apply else 'to merge'}: {report.losers}")
        print("rows re-pointed: " + " ".join(f"{k}={v}" for k, v in report.repointed.items()))
    print(f"qdrant re-pointed: {report.qdrant_repointed}")
    print(f"qdrant pending: {report.qdrant_pending}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Merge duplicate scholarship records (004). Dry-run unless --apply is given.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="merge (the default is a dry-run that changes nothing)")
    mode.add_argument("--dry-run", action="store_true", help="report only (the default)")
    args = parser.parse_args(argv)
    from app.data.repositories.db import SessionLocal

    with SessionLocal() as session:
        report = run(session, apply=args.apply)
    _print(report, apply=args.apply)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
