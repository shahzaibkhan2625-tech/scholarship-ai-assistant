"""The official-page confirmation step (004 FR-VERIFY-1, 3, 4, 11; ADR-0013, ADR-0017; research R-05, R-06, R-09).

For each `listed` record: find its OWN page from the registry listing's anchors (never from the model), fetch it, extract
ONCE, ground every fact against the page text with a deterministic check, store the grounded facts with their evidence,
index the fetched page, and promote the record to `verified` ONLY when ADR-0013 decision 1 holds (in
`scholarship_repo.promote_to_verified`, the single writer). Anything else stays `listed` with a recorded reason class.

It is a deterministic workflow, not an agent. Every provider request (the extraction and the embedding of the page) is
made inside `llm_priority(Priority.BACKFILL)`, so the budget gate keeps the user-facing reserve intact and the daily
backfill share bounds the work. Failure rules (spec FR-VERIFY-11, tasks T530):

- a gate refusal  -> `deferred`, `gate_deferred`, retried at the gate's own retry time, the pass stops, no attempt counted;
- quota or outage -> `deferred`, `provider_quota` / `provider_error`, the pass stops; an unparseable reply -> `provider_parse`,
  the pass continues; a missing key counts no attempt (the provider was never reached);
- a fetch failure -> `fetch_failed` with back-off, and source health is never touched (the step does not log fetches);
- a truncated page, a missing deadline or no grounded eligibility -> `not_qualified`, the record stays `listed` and the
  facts that did ground are kept;
- any other exception rolls back and leaves the record, `last_verified_at` and the lifecycle as they were.

`official_scholarship_url` is replaced only on promotion. Nothing here logs a name, a URL path, page text or a secret.

Operator CLI: `python -m app.services.record_confirmation {status | dry-run | run --limit N}`."""

import argparse
import logging
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.llm_gate import (
    LlmBudgetDeferred,
    LlmError,
    LlmGateNotInstalled,
    LlmPriorityMissing,
    LlmQuotaExhausted,
    LlmResponseUnparseable,
    LlmTemporarilyUnavailable,
    Priority,
    llm_priority,
)
from app.data.repositories import record_confirmation_repo, scholarship_repo
from app.data.repositories.db import safe_rollback
from app.models.scholarship import Scholarship, VerificationStatus
from app.models.source import AccessMethod, ScholarshipSource, SourceRegistry, SourceStatus
from app.rag.embed import ingest_html_page
from app.rag.loaders import load_html
from app.services import content_fingerprint, field_authority
from app.services.fact_grounding import ground_facts
from app.sources.connectors.official_fetch import resolve_fetch_target
from app.tools.extract_requirements import extract_requirements_from_page
from app.tools.find_detail_link import DetailLinkResult, find_detail_links
from app.tools.web_fetch import fetch_url

logger = logging.getLogger(__name__)

__all__ = ["DrainResult", "SourceReport", "drain_record_confirmation", "dry_run", "main", "status_report"]

_APPROVED = (SourceStatus.ACTIVE, SourceStatus.FAILING)  # `failing` is approved-but-degraded (ADR-0008)
_DRY_RUN_LIMIT = 100000


def _sleep(seconds: float) -> None:
    """The one place the step waits (the source's own pacing): a test seam."""
    time.sleep(seconds)


@dataclass
class DrainResult:
    considered: int = 0  # due `listed` records the pass looked at
    promoted: int = 0
    not_qualified: int = 0
    not_found: int = 0
    fetch_failed: int = 0
    deferred: int = 0  # a gate refusal
    provider_failed: int = 0  # quota, outage, unparseable reply, missing key
    errors: int = 0  # an unexpected exception: rolled back, nothing changed
    stopped: str | None = None  # the reason class that ended the pass early

    def line(self) -> str:
        return " ".join(f"{k}={v}" for k, v in self.__dict__.items() if v not in (None, 0) or k == "considered")


@dataclass
class SourceReport:
    domain: str
    counts: Counter = field(default_factory=Counter)


# -- selection -------------------------------------------------------------------------------------------------------------


def _approved_source(db: Session, scholarship_id) -> SourceRegistry | None:
    stmt = (
        select(SourceRegistry)
        .join(ScholarshipSource, ScholarshipSource.source_id == SourceRegistry.id)
        .where(
            ScholarshipSource.scholarship_id == scholarship_id,
            SourceRegistry.status.in_(_APPROVED),
            SourceRegistry.access_method == AccessMethod.WEB,
        )
        .order_by(ScholarshipSource.retrieved_at.asc(), SourceRegistry.id.asc())
    )
    return db.execute(stmt).scalars().first()


def _group_by_source(db: Session, ids: Sequence) -> list[tuple[SourceRegistry | None, list[Scholarship]]]:
    """The due records grouped by their approved source, in the order each source first appears, so a source's listing
    page is fetched once per pass. Records with no approved source are grouped under `None`."""
    groups: dict[object, tuple[SourceRegistry | None, list[Scholarship]]] = {}
    for scholarship_id in ids:
        scholarship = db.get(Scholarship, scholarship_id)
        if scholarship is None or scholarship.verification_status != VerificationStatus.LISTED:
            continue
        source = _approved_source(db, scholarship_id)
        key = source.id if source is not None else None
        groups.setdefault(key, (source, []))[1].append(scholarship)
    return list(groups.values())


def _prefixes(source: SourceRegistry) -> tuple[str, ...]:
    return tuple((source.extraction_rules or {}).get("allowed_path_prefixes") or ())


def _delay(source: SourceRegistry) -> float:
    value = (source.constraints or {}).get("min_request_delay_seconds")
    return float(value) if isinstance(value, (int, float)) and value > 0 else 0.0


def _source_names(db: Session, source: SourceRegistry) -> list[str]:
    """The names of EVERY record linked to the source, not only the due ones: the finder must know the other records of
    the listing so that a container holding a neighbour's card is never taken for this record's card."""
    stmt = (
        select(Scholarship.name)
        .join(ScholarshipSource, ScholarshipSource.scholarship_id == Scholarship.id)
        .where(ScholarshipSource.source_id == source.id)
        .distinct()
    )
    return list(db.execute(stmt).scalars().all())


def _find_links(
    db: Session, source: SourceRegistry, listing_url: str, html: str, records: list[Scholarship]
) -> dict[str, DetailLinkResult]:
    names = _source_names(db, source)
    for record in records:  # a due record is always among the names
        if record.name not in names:
            names.append(record.name)
    found = find_detail_links(
        html, listing_url=listing_url, source_domain=source.domain, names=names, allowed_path_prefixes=_prefixes(source)
    )
    return {record.name: found[record.name] for record in records}


# -- one record ------------------------------------------------------------------------------------------------------------


def _outcome(db: Session, scholarship_id, now: datetime, **kwargs) -> None:
    record_confirmation_repo.record_outcome(db, scholarship_id, now=now, **kwargs)
    db.commit()


def _extract(db, record, source, link_url, page_text, html, fingerprint, now, extract, index, result: DrainResult) -> bool:
    """Extract, ground, store, index and promote one record whose own page was fetched. Returns True when the pass
    must stop (the gate refused or the provider is out)."""
    try:
        extracted = extract(page_text, source_url=link_url)
    except LlmPriorityMissing:
        raise
    except (LlmBudgetDeferred, LlmTemporarilyUnavailable, LlmGateNotInstalled) as exc:
        retry_at = getattr(exc, "retry_at", None) or now + timedelta(seconds=settings.llm_unavailable_retry_seconds)
        _outcome(db, record.id, now, state="deferred", last_reason="gate_deferred", retry_at=retry_at, official_page_url=link_url)
        result.deferred += 1
        result.stopped = "gate_deferred"
        return True
    except LlmQuotaExhausted as exc:
        _outcome(db, record.id, now, state="deferred", last_reason="provider_quota", attempted=True,
                 retry_at=exc.retry_at, official_page_url=link_url)
        result.provider_failed += 1
        result.stopped = "provider_quota"
        return True
    except LlmResponseUnparseable:
        _outcome(db, record.id, now, state="deferred", last_reason="provider_parse", attempted=True, official_page_url=link_url)
        result.provider_failed += 1
        return False  # an unparseable reply is per record: the next record may be fine
    except LlmError as exc:
        reached = type(exc).__name__ != "LlmNotConfiguredError"  # a missing key never reached the provider
        _outcome(db, record.id, now, state="deferred", last_reason="provider_error", attempted=reached, official_page_url=link_url)
        result.provider_failed += 1
        result.stopped = "provider_error"
        return True

    grounded = ground_facts(page_text, extracted)
    scholarship_repo.store_confirmed_facts(
        db, record.id, grounded, source_id=source.id, now=now, deadline_resolution=_deadline_resolution(db, record, grounded, source, now)
    )
    _outcome(
        db, record.id, now, state="extracted", attempted=True, official_page_url=link_url, page_fingerprint=fingerprint,
        truncated=grounded.truncated, deadline_kind=grounded.deadline_kind,
        eligibility_grounded_count=grounded.eligibility_grounded_count,
    )

    stop = _index_page(index, html, link_url, record, result)  # D-2: the OWN page of the record is what is indexed
    promotion = scholarship_repo.promote_to_verified(db, record.id, now=now)
    if promotion.promoted:
        result.promoted += 1
    elif promotion.reason != "already_verified":
        _outcome(db, record.id, now, state="not_qualified", last_reason=promotion.reason)
        result.not_qualified += 1
    return stop


def _index_page(index, html: str, link_url: str, record, result: DrainResult) -> bool:
    """Best effort: a failure to index never undoes the extraction. A refusal or an outage of the embedding provider ends
    the pass (the next record would be refused too)."""
    try:
        # the store step has just updated the row: its degree level and its single country code are the stored ones
        index(
            html, source_url=link_url, scholarship_id=str(record.id),
            degree_level=record.degree_level.value if record.degree_level else None, country=record.country,
        )
    except LlmPriorityMissing:
        raise
    except LlmError as exc:
        logger.info("confirmation index refused: %s", type(exc).__name__)
        result.stopped = result.stopped or "index_refused"
        return True
    except Exception as exc:  # noqa: BLE001 - e.g. the vector store is not configured: indexing is best effort
        logger.info("confirmation index failed: %s", type(exc).__name__)
    return False


def _deadline_resolution(db, record, grounded, source, now):
    """The UNCHANGED conflict policy decides a disagreement between the stored deadline and the confirmed one (004 FR-VERIFY-10).
    A stored value counts as official only when an earlier confirmation stored it with its evidence."""
    if grounded.deadline_kind != "date" or grounded.deadline is None or record.deadline is None:
        return None
    stored_field = scholarship_repo.field_row(db, record.id, "deadline")
    official = field_authority.came_from_confirmation(stored_field)
    stored_at = (stored_field.last_verified_at if official and stored_field.last_verified_at else None) or record.retrieved_at
    return field_authority.resolve_confirmed_vs_stored(
        stored_value=record.deadline, stored_official=official, stored_at=stored_at,
        new_value=grounded.deadline, new_at=now, source_id=str(source.id),
    )


def _process_record(db, record, source, links, fetch, sleep, extract, index, now, result: DrainResult) -> bool:
    link = links[record.name]
    if not link.found:
        _outcome(db, record.id, now, state="not_found", link_reason=link.reason)
        result.not_found += 1
        return False

    delay = _delay(source)
    if delay > 0:
        sleep(delay)
    page = fetch(link.url)
    if not page.success or not page.html:
        _outcome(db, record.id, now, state="fetch_failed", last_reason="fetch_error")
        result.fetch_failed += 1
        return False

    fingerprint = content_fingerprint.fingerprint_html(page.html)
    row = record_confirmation_repo.get(db, record.id)
    if row is not None and row.state == "not_qualified" and row.page_fingerprint == fingerprint and row.official_page_url == link.url:
        # the same page that did not qualify last time: no provider request, only a longer wait
        _outcome(db, record.id, now, state="not_qualified", last_reason=row.last_reason)
        result.not_qualified += 1
        return False

    page_text = load_html(page.html, source_url=link.url, scholarship_id="").text
    return _extract(db, record, source, link.url, page_text, page.html, fingerprint, now, extract, index, result)


def _process_source(db, source, records, fetch, sleep, extract, index, now, result: DrainResult) -> bool:
    """One source's due records. Returns True when the whole pass must stop."""
    if source is None:
        for record in records:
            _outcome(db, record.id, now, state="not_found", last_reason="source_not_approved")
            result.not_found += 1
        return False

    listing_url = resolve_fetch_target(source).url
    listing = fetch(listing_url)  # ONCE per source per pass
    if not listing.success or not listing.html:
        for record in records:
            _outcome(db, record.id, now, state="fetch_failed", last_reason="fetch_error")
            result.fetch_failed += 1
        return False
    links = _find_links(db, source, listing_url, listing.html, records)

    for record in records:
        try:
            if _process_record(db, record, source, links, fetch, sleep, extract, index, now, result):
                return True
        except LlmPriorityMissing:
            raise  # a programming error, never an outage
        except Exception as exc:  # noqa: BLE001 - nothing of this record was committed: roll back and go on
            safe_rollback(db)
            result.errors += 1
            logger.warning("record confirmation failed: %s", type(exc).__name__)
    return False


def drain_record_confirmation(
    db: Session,
    *,
    now: datetime | None = None,
    limit: int | None = None,
    fetch: Callable | None = None,
    extract: Callable | None = None,
    sleep: Callable[[float], None] | None = None,
    index: Callable | None = None,
) -> DrainResult:
    """One pass: look at up to `limit` due `listed` records (default `CONFIRM_BATCH`), oldest first. The seams default
    to the real fetch, extraction, pacing and indexing."""
    now = now or datetime.now(timezone.utc)
    limit = settings.confirm_batch if limit is None else limit
    fetch = fetch if fetch is not None else fetch_url
    extract = extract if extract is not None else extract_requirements_from_page
    sleep = sleep if sleep is not None else _sleep
    index = index if index is not None else ingest_html_page

    ids = record_confirmation_repo.list_due(db, now, limit)
    db.commit()  # end the read transaction before any network or provider call
    result = DrainResult(considered=len(ids))
    if not ids:
        return result
    groups = _group_by_source(db, ids)
    db.commit()
    result.considered = sum(len(records) for _, records in groups)
    with llm_priority(Priority.BACKFILL):
        for source, records in groups:
            if _process_source(db, source, records, fetch, sleep, extract, index, now, result):
                break
    return result


# -- read-only views for the operator ---------------------------------------------------------------------------------------


def dry_run(db: Session, *, limit: int | None = None, fetch: Callable | None = None) -> list[SourceReport]:
    """HTTP only: fetch each source's listing page once and report, per source, how many due records have a findable page
    and how many do not (by reason class). NO provider request and NO write: the transaction is rolled back at the end."""
    fetch = fetch if fetch is not None else fetch_url
    now = datetime.now(timezone.utc)
    reports: list[SourceReport] = []
    ids = record_confirmation_repo.list_due(db, now, _DRY_RUN_LIMIT if limit is None else limit)
    for source, records in _group_by_source(db, ids):
        if source is None:
            report = SourceReport("(no approved source)")
            report.counts["source_not_approved"] = len(records)
            reports.append(report)
            continue
        report = SourceReport(source.domain)
        listing_url = resolve_fetch_target(source).url
        listing = fetch(listing_url)
        if not listing.success or not listing.html:
            report.counts["listing_unreachable"] = len(records)
        else:
            for link in _find_links(db, source, listing_url, listing.html, records).values():
                report.counts["found" if link.found else link.reason] += 1
        reports.append(report)
    db.rollback()
    return reports


def status_report(db: Session) -> dict:
    listed = db.execute(
        select(func.count()).select_from(Scholarship).where(Scholarship.verification_status == VerificationStatus.LISTED)
    ).scalar_one()
    return {
        "listed": listed,
        "states": record_confirmation_repo.count_by_state(db),
        "reasons": record_confirmation_repo.count_by_reason(db),
    }


# -- operator CLI ----------------------------------------------------------------------------------------------------------


def _install_gate() -> None:
    from app.services.llm_budget import BudgetConfig, DbLlmGate
    from app.services.llm_usage import install_db_usage_recorder
    from app.core.llm_gate import install_gate

    install_gate(DbLlmGate(BudgetConfig.from_settings(settings)))
    install_db_usage_recorder()  # 006: the CLI measures its provider calls too


def _cmd_status(args: argparse.Namespace) -> int:
    from app.data.repositories.db import SessionLocal

    with SessionLocal() as session:
        report = status_report(session)
    print(f"listed records: {report['listed']}")
    for state in record_confirmation_repo.STATES:
        print(f"state {state}: {report['states'].get(state, 0)}")
    for reason, count in sorted(report["reasons"].items()):
        print(f"reason {reason}: {count}")
    return 0


def _cmd_dry_run(args: argparse.Namespace) -> int:
    from app.data.repositories.db import SessionLocal

    with SessionLocal() as session:
        reports = dry_run(session, limit=args.limit)
    print("dry run: HTTP only, no provider request, nothing written")
    for report in reports:
        counts = ", ".join(f"{name}={count}" for name, count in sorted(report.counts.items())) or "nothing due"
        print(f"source {report.domain}: {counts}")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    from app.data.repositories.db import SessionLocal

    _install_gate()
    with SessionLocal() as session:
        result = drain_record_confirmation(session, limit=args.limit)
    print(f"run: {result.line()}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Official-page confirmation of listed scholarship records (004).")
    commands = parser.add_subparsers(dest="command", required=True)
    status_cmd = commands.add_parser("status", help="counts per state and reason class (read-only)")
    status_cmd.set_defaults(run=_cmd_status)
    dry_cmd = commands.add_parser("dry-run", help="HTTP only: how many due records have a findable page (no provider request)")
    dry_cmd.add_argument("--limit", type=int, help="look at no more than this many due records")
    dry_cmd.set_defaults(run=_cmd_dry_run)
    run_cmd = commands.add_parser("run", help="one pass, the same as the scheduler step, under the backfill class")
    run_cmd.add_argument("--limit", type=int, help="look at no more than this many due records (default CONFIRM_BATCH)")
    run_cmd.set_defaults(run=_cmd_run)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
