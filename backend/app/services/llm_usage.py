"""LLM usage: the database recorder and the usage report (006, FR-TOKEN-1, FR-TOKEN-4, FR-TOKEN-5).

`DbUsageRecorder` is installed beside the budget gate. It writes one row per provider call in its own short session, like
the gate's counter, and observes only: it never changes an admission decision and a failure to write is swallowed by the
wrapper (the call still returns its result). `build_report` is the single source of the operator's view, the CLI report and
the paid-tier decision input. It states measurements: it never recommends anything (O-1)."""

import logging
from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.budget_day import budget_day
from app.core.config import settings
from app.core.llm_gate import install_usage_recorder
from app.core.llm_usage import UsageRecord
from app.data.repositories import llm_budget_repo, llm_usage_repo

__all__ = [
    "DEFAULT_GROUP_BY",
    "DbUsageRecorder",
    "GROUPS",
    "build_report",
    "default_window",
    "install_db_usage_recorder",
]

logger = logging.getLogger(__name__)

GROUPS = ("day", "request_type", "priority_class", "source")
DEFAULT_GROUP_BY = ["day", "request_type", "priority_class"]
DEFAULT_WINDOW_DAYS = 7
MONTH_DAYS = 30
WEEK_DAYS = 7
COST_NOTE_PRICED = (
    "cost = input tokens x input price + (output tokens + thinking tokens) x output price, over measured calls only; "
    "embed calls and unmeasured calls carry no token counts and are not priced"
)
COST_NOTE_UNPRICED = "prices not configured"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DbUsageRecorder:
    def __init__(
        self,
        tz: ZoneInfo,
        *,
        session_factory: Callable[[], Session] | None = None,
        clock: Callable[[], datetime] = _utcnow,
    ) -> None:
        if session_factory is None:
            from app.data.repositories.db import SessionLocal

            session_factory = SessionLocal
        self._tz = tz
        self._session_factory = session_factory
        self._clock = clock

    def record(self, record: UsageRecord) -> None:
        day = budget_day(self._clock(), self._tz)
        with self._session_factory() as db:
            llm_usage_repo.add(
                db,
                budget_day=day,
                request_type=record.request_type.value,
                priority_class=record.priority_class.value,
                source_id=record.source_id,
                model=record.model,
                input_tokens=record.input_tokens,
                output_tokens=record.output_tokens,
                thinking_tokens=record.thinking_tokens,
                total_tokens=record.total_tokens,
                input_chars=record.input_chars,
                measured=record.measured,
                outcome=record.outcome,
            )
            db.commit()


def install_db_usage_recorder() -> None:
    """Install the database recorder with the configured budget timezone. Called wherever a gate is installed."""
    install_usage_recorder(DbUsageRecorder(ZoneInfo(settings.llm_budget_timezone)))


def default_window(today: date, days: int = DEFAULT_WINDOW_DAYS) -> tuple[date, date]:
    return today - timedelta(days=days - 1), today


def _iso(value) -> str | None:
    return None if value is None else str(value.isoformat() if hasattr(value, "isoformat") else value)


def _round(value: float | None) -> float | None:
    return None if value is None else round(float(value), 6)


def build_report(
    db: Session,
    *,
    from_: date,
    to: date,
    group_by: Sequence[str] | None = None,
    sources: int | None = None,
) -> dict:
    groups = list(group_by) if group_by else list(DEFAULT_GROUP_BY)
    rows = llm_usage_repo.sums(db, from_, to, groups)
    days = []
    for row in rows:
        shaped = dict(row)
        if "budget_day" in shaped:
            shaped["budget_day"] = _iso(shaped["budget_day"])
        if "source_id" in shaped:
            shaped["source_id"] = None if shaped["source_id"] is None else str(shaped["source_id"])
        days.append(shaped)

    deferrals: dict[str, dict[str, int]] = {}
    for day, priority_class, count in llm_budget_repo.events_by_day(db, from_, to, "deferred"):
        deferrals.setdefault(day.isoformat(), {})[priority_class] = int(count)

    configured = settings.llm_prices_configured
    report: dict = {
        "from": from_.isoformat(),
        "to": to.isoformat(),
        "group_by": groups,
        "days": days,
        "per_call": llm_usage_repo.percentiles(db, from_, to),
        "deferrals": deferrals,
        "prices": {"configured": configured, "currency": settings.llm_price_currency},
    }

    measured_days = llm_usage_repo.measured_days(db, from_, to)
    days_with_rows = llm_usage_repo.days_with_rows(db, from_, to)
    cost = _cost(db, from_, to, measured_days) if configured else None
    report["cost"] = cost
    report["cost_note"] = COST_NOTE_PRICED if configured else COST_NOTE_UNPRICED

    by_class = llm_usage_repo.sums(db, from_, to, ["priority_class"])
    need = {}
    for row in by_class:
        per_day = days_with_rows or 1
        need[row["priority_class"]] = {
            "calls_per_day": _round(row["calls"] / per_day),
            "input_tokens_per_day": _round(row["input_tokens"] / per_day),
            "output_tokens_per_day": _round(row["output_tokens"] / per_day),
            "thinking_tokens_per_day": _round(row["thinking_tokens"] / per_day),
        }
    report["paid_tier_input"] = {
        "measured_days": measured_days,
        "days_with_rows": days_with_rows,
        "need_by_class": need,
        "deferral_backlog": sum(n for by_class_ in deferrals.values() for n in by_class_.values()),
        "monthly_cost_at_configured_prices": cost["per_month_projected"] if cost else None,
    }

    projection = None
    if sources is not None:
        mean = llm_usage_repo.calls_per_source_per_day(db, from_, to)
        projection = {
            "sources": sources,
            "calls_per_source_per_day": _round(mean),
            "estimated_daily_calls": None if mean is None else _round(mean * sources),
            "label": "estimate",
        }
    report["projection"] = projection
    return report


def _cost(db: Session, from_: date, to: date, measured_days: int) -> dict:
    """Cost over MEASURED calls only. Prices are per million tokens; output includes thinking tokens."""
    price_in = settings.llm_price_input_per_mtok
    price_out = settings.llm_price_output_per_mtok
    per_day: dict[str, float] = {}
    for day, input_tokens, output_tokens, thinking_tokens in llm_usage_repo.measured_token_sums_by_day(db, from_, to):
        amount = (input_tokens * price_in + (output_tokens + thinking_tokens) * price_out) / 1_000_000
        per_day[day.isoformat()] = _round(float(amount))
    mean = (sum(per_day.values()) / measured_days) if measured_days else None
    return {
        "currency": settings.llm_price_currency,
        "per_day": per_day,
        "per_week": _round(None if mean is None else mean * WEEK_DAYS),
        "per_month_projected": _round(None if mean is None else mean * MONTH_DAYS),
    }
