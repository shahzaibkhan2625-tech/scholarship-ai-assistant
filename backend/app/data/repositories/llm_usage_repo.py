"""SQL for the LLM usage rows (006, data-model.md B1). No policy lives here: the recorder, the report and the retention
step decide what to write and what to read. Sums over no measured values are 0 in the SUM columns; the token columns of a
row stay NULL when the provider returned no number (FR-TOKEN-2)."""

import uuid
from collections.abc import Sequence
from datetime import date

from sqlalchemy import Integer, cast, delete, distinct, func, select
from sqlalchemy.orm import Session

from app.models.llm_usage import LlmUsage

GROUP_COLUMNS = {
    "day": ("budget_day", LlmUsage.budget_day),
    "request_type": ("request_type", LlmUsage.request_type),
    "priority_class": ("priority_class", LlmUsage.priority_class),
    "source": ("source_id", LlmUsage.source_id),
}


def add(
    db: Session,
    *,
    budget_day: date,
    request_type: str,
    priority_class: str,
    source_id: uuid.UUID | None,
    model: str | None,
    input_tokens: int | None,
    output_tokens: int | None,
    thinking_tokens: int | None,
    total_tokens: int | None,
    input_chars: int | None,
    measured: bool,
    outcome: str = "ok",
) -> LlmUsage:
    row = LlmUsage(
        budget_day=budget_day, request_type=request_type, priority_class=priority_class, source_id=source_id, model=model,
        input_tokens=input_tokens, output_tokens=output_tokens, thinking_tokens=thinking_tokens, total_tokens=total_tokens,
        input_chars=input_chars, measured=measured, outcome=outcome,
    )
    db.add(row)
    db.flush()
    return row


def sums(db: Session, from_day: date, to_day: date, group_by: Sequence[str]) -> list[dict]:
    """One row per group over `[from_day, to_day]`, in a deterministic order (the group columns ascending)."""
    unknown = [g for g in group_by if g not in GROUP_COLUMNS]
    if unknown:
        raise ValueError(f"unknown group_by: {unknown}")
    group_cols = [GROUP_COLUMNS[g][1] for g in group_by]
    measured = cast(LlmUsage.measured, Integer)
    stmt = select(
        *group_cols,
        func.count(LlmUsage.id).label("calls"),
        func.coalesce(func.sum(measured), 0).label("measured_calls"),
        func.coalesce(func.sum(_zero(LlmUsage.input_tokens)), 0).label("input_tokens"),
        func.coalesce(func.sum(_zero(LlmUsage.output_tokens)), 0).label("output_tokens"),
        func.coalesce(func.sum(_zero(LlmUsage.thinking_tokens)), 0).label("thinking_tokens"),
        func.coalesce(func.sum(_zero(LlmUsage.input_chars)), 0).label("input_chars"),
    ).where(LlmUsage.budget_day >= from_day, LlmUsage.budget_day <= to_day)
    if group_cols:
        stmt = stmt.group_by(*group_cols).order_by(*[c.asc().nulls_first() for c in group_cols])
    rows = []
    for record in db.execute(stmt):
        data = {GROUP_COLUMNS[g][0]: getattr(record, GROUP_COLUMNS[g][0]) for g in group_by}
        calls, measured_calls = int(record.calls), int(record.measured_calls)
        data.update(
            calls=calls, measured_calls=measured_calls, unmeasured_calls=calls - measured_calls,
            input_tokens=int(record.input_tokens), output_tokens=int(record.output_tokens),
            thinking_tokens=int(record.thinking_tokens), input_chars=int(record.input_chars),
        )
        rows.append(data)
    return rows


def _zero(column):
    return func.coalesce(column, 0)


def percentiles(db: Session, from_day: date, to_day: date) -> dict[str, dict[str, float | None]]:
    """p50 and p95 of input and output tokens per request type over MEASURED rows only (an unmeasured row has no tokens and
    must not pull a percentile to zero). A request type with no measured row reports NULLs."""
    result = {rt: {"p50_input": None, "p95_input": None, "p50_output": None, "p95_output": None} for rt in ("generate", "embed")}
    stmt = (
        select(
            LlmUsage.request_type,
            func.percentile_cont(0.5).within_group(LlmUsage.input_tokens.asc()),
            func.percentile_cont(0.95).within_group(LlmUsage.input_tokens.asc()),
            func.percentile_cont(0.5).within_group(LlmUsage.output_tokens.asc()),
            func.percentile_cont(0.95).within_group(LlmUsage.output_tokens.asc()),
        )
        .where(
            LlmUsage.budget_day >= from_day, LlmUsage.budget_day <= to_day, LlmUsage.measured.is_(True),
            LlmUsage.input_tokens.is_not(None), LlmUsage.output_tokens.is_not(None),
        )
        .group_by(LlmUsage.request_type)
    )
    for request_type, p50_in, p95_in, p50_out, p95_out in db.execute(stmt):
        result[request_type] = {
            "p50_input": _num(p50_in), "p95_input": _num(p95_in), "p50_output": _num(p50_out), "p95_output": _num(p95_out),
        }
    return result


def _num(value) -> float | int | None:
    if value is None:
        return None
    number = float(value)
    return int(number) if number.is_integer() else number


def measured_days(db: Session, from_day: date, to_day: date) -> int:
    """Distinct budget days with at least one measured row."""
    return int(
        db.execute(
            select(func.count(distinct(LlmUsage.budget_day))).where(
                LlmUsage.budget_day >= from_day, LlmUsage.budget_day <= to_day, LlmUsage.measured.is_(True)
            )
        ).scalar_one()
    )


def days_with_rows(db: Session, from_day: date, to_day: date) -> int:
    return int(
        db.execute(
            select(func.count(distinct(LlmUsage.budget_day))).where(LlmUsage.budget_day >= from_day, LlmUsage.budget_day <= to_day)
        ).scalar_one()
    )


def calls_per_source_per_day(db: Session, from_day: date, to_day: date) -> float | None:
    """The mean number of calls per (source, day) over rows that carry a source; None when there is none."""
    per_pair = (
        select(func.count(LlmUsage.id).label("n"))
        .where(LlmUsage.budget_day >= from_day, LlmUsage.budget_day <= to_day, LlmUsage.source_id.is_not(None))
        .group_by(LlmUsage.source_id, LlmUsage.budget_day)
        .subquery()
    )
    value = db.execute(select(func.avg(per_pair.c.n))).scalar_one()
    return None if value is None else float(value)


def measured_token_sums_by_day(db: Session, from_day: date, to_day: date) -> list[tuple[date, int, int, int]]:
    """(budget day, input tokens, output tokens, thinking tokens) over MEASURED rows only, one tuple per day with any, in day
    order. The cost is computed from these, so an unmeasured row never carries a price."""
    stmt = (
        select(
            LlmUsage.budget_day,
            func.coalesce(func.sum(LlmUsage.input_tokens), 0),
            func.coalesce(func.sum(LlmUsage.output_tokens), 0),
            func.coalesce(func.sum(_zero(LlmUsage.thinking_tokens)), 0),
        )
        .where(LlmUsage.budget_day >= from_day, LlmUsage.budget_day <= to_day, LlmUsage.measured.is_(True))
        .group_by(LlmUsage.budget_day)
        .order_by(LlmUsage.budget_day)
    )
    return [(day, int(i), int(o), int(t)) for day, i, o, t in db.execute(stmt)]


def measured_count(db: Session) -> int:
    """How many rows are measured (post-deploy check 23 reads this through its own SQL helper)."""
    return int(db.execute(select(func.count(LlmUsage.id)).where(LlmUsage.measured.is_(True))).scalar_one())


def count_older_than(db: Session, cutoff_day: date) -> int:
    """How many rows `prune_older_than` would delete (days before `cutoff_day`; the cutoff day itself is kept)."""
    return int(db.execute(select(func.count(LlmUsage.id)).where(LlmUsage.budget_day < cutoff_day)).scalar_one())


def prune_older_than(db: Session, cutoff_day: date) -> int:
    return db.execute(delete(LlmUsage).where(LlmUsage.budget_day < cutoff_day)).rowcount or 0
