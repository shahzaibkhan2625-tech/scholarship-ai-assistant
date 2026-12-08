"""Operator CLI: the LLM usage report as text (006 FR-TOKEN-4, FR-PROC-1).

    python -m app.services.llm_usage_report [--days N] [--sources N]

The same figures as `GET /monitoring/usage` (one function builds both), for reading on the server without a token. It is
read-only: it opens no write transaction, installs no gate and makes no provider request. It states measurements, never a
recommendation: the paid-tier decision is the owner's (O-1). Prices come from the settings; with none set no cost is
computed."""

import argparse
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.core.budget_day import budget_day
from app.core.config import settings
from app.services import llm_usage

__all__ = ["main"]


def _positive(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"not a whole number: {value!r}") from exc
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def _line_for(row: dict) -> str:
    keys = [k for k in ("budget_day", "request_type", "priority_class", "source_id") if k in row]
    label = " ".join(str(row[k]) for k in keys) or "all"
    return (
        f"  {label}: calls={row['calls']} measured={row['measured_calls']} unmeasured={row['unmeasured_calls']} "
        f"input_tokens={row['input_tokens']} output_tokens={row['output_tokens']} "
        f"thinking_tokens={row['thinking_tokens']} input_chars={row['input_chars']}"
    )


def render(report: dict) -> str:
    out = [f"usage report {report['from']} to {report['to']} (numbers only; no prompt, reply or page text)"]
    if not report["days"]:
        out.append("no usage rows in this window")
    else:
        out.append("tokens (measured and unmeasured calls are kept apart; an unmeasured call has no token counts):")
        out.extend(_line_for(row) for row in report["days"])
    out.append("per-call tokens (measured calls only):")
    for request_type, values in sorted(report["per_call"].items()):
        shown = ", ".join(f"{name}={'-' if value is None else value}" for name, value in values.items())
        out.append(f"  {request_type}: {shown}")
    if report["deferrals"]:
        out.append("deferrals by day and class (from the budget ledger):")
        for day in sorted(report["deferrals"]):
            out.append(f"  {day}: " + ", ".join(f"{cls}={n}" for cls, n in sorted(report["deferrals"][day].items())))
    prices = report["prices"]
    out.append(f"prices: {'configured' if prices['configured'] else 'not configured'} ({prices['currency']})")
    cost = report["cost"]
    if cost is None:
        out.append(f"cost: not computed ({report['cost_note']})")
    else:
        out.append(f"cost ({cost['currency']}): per week {cost['per_week']}, per month projected {cost['per_month_projected']}")
        out.append(f"  note: {report['cost_note']}")
        for day, amount in cost["per_day"].items():
            out.append(f"  {day}: {amount}")
    block = report["paid_tier_input"]
    out.append("paid-tier decision input (measurements only):")
    out.append(
        f"  measured_days={block['measured_days']} days_with_rows={block['days_with_rows']} "
        f"deferral_backlog={block['deferral_backlog']} monthly_cost_at_configured_prices={block['monthly_cost_at_configured_prices']}"
    )
    for cls, need in sorted(block["need_by_class"].items()):
        out.append(
            f"  {cls}: calls_per_day={need['calls_per_day']} input_tokens_per_day={need['input_tokens_per_day']} "
            f"output_tokens_per_day={need['output_tokens_per_day']} thinking_tokens_per_day={need['thinking_tokens_per_day']}"
        )
    projection = report["projection"]
    if projection is not None:
        out.append(
            f"projection ({projection['label']}): {projection['sources']} source(s) at {projection['calls_per_source_per_day']} "
            f"calls per source per day = {projection['estimated_daily_calls']} calls per day"
        )
    return "\n".join(out)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LLM usage report (006): tokens by day, type, class and source (read-only).")
    parser.add_argument("--days", type=_positive, default=llm_usage.DEFAULT_WINDOW_DAYS, help="window in budget days (default 7)")
    parser.add_argument("--sources", type=_positive, help="add a projection line for this many sources (an estimate)")
    args = parser.parse_args(argv)

    from app.data.repositories.db import SessionLocal

    today = budget_day(datetime.now(timezone.utc), ZoneInfo(settings.llm_budget_timezone))
    first, last = llm_usage.default_window(today, args.days)
    with SessionLocal() as session:
        report = llm_usage.build_report(session, from_=first, to=last, sources=args.sources)
    print(render(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
