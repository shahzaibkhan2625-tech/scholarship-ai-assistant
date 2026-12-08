"""Source-monitoring routes (002 FR-MON-1/5). Bearer auth like every other
router; starting a run and reading one run (it embeds fetch-log rows) are operator-only
(010 FR-AUTHZ-1), the run list is open to any signed-in user. There is deliberately no way to pass a source list: a run always
covers the governed set `run_source_monitor` loads itself."""

import logging
import uuid
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_operator
from app.core.budget_day import budget_day
from app.core.config import settings
from app.data.repositories import monitoring_repo
from app.data.repositories.db import SessionLocal, get_db
from app.models.monitoring import MonitoringTrigger
from app.models.user import User
from app.schemas.monitoring import (
    BudgetRequestType,
    BudgetSource,
    BudgetView,
    MonitoringRunDetail,
    MonitoringRunRead,
    UsageView,
)
from app.schemas.source import SourceFetchLogRead
from app.services import llm_budget, llm_usage
from app.workflows.source_monitor.graph import run_source_monitor

logger = logging.getLogger(__name__)

router = APIRouter()


def _execute_run(run_id: uuid.UUID) -> None:
    """Background body: its own session (the request's is closed by then).
    `run_source_monitor` marks the run failed itself if it raises."""
    with SessionLocal() as session:
        try:
            run_source_monitor(session, trigger=MonitoringTrigger.MANUAL, run_id=run_id)
        except Exception:  # noqa: BLE001
            logger.exception("manual monitoring run %s failed", run_id)


@router.get(
    "/monitoring/budget",
    response_model=BudgetView,
    responses={403: {"description": "operator access required"}},
)
def get_budget_view(
    current_user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> BudgetView:
    """003 FR-OBS-5: today's LLM budget numbers and each source's cadence, read-only. Uses the same read
    helpers as `/metrics`, so the two never disagree; no secret, provider payload or page content."""
    snapshot = llm_budget.budget_snapshot(db)
    sources = llm_budget.source_cadence_rows(db)
    request_types = {
        name: BudgetRequestType(
            allowance=view.allowance,
            reserve=view.reserve,
            used=view.used,
            remaining=view.remaining,
            paused_until=view.paused_until,
            observed_limit=view.observed_limit,
            **view.events,
        )
        for name, view in snapshot.request_types.items()
    }
    return BudgetView(
        budget_day=snapshot.budget_day,
        reset_at=snapshot.reset_at,
        classify_pending=snapshot.classify_pending,
        request_types=request_types,
        sources=[BudgetSource(**vars(row)) for row in sources],
    )


@router.get(
    "/monitoring/usage",
    response_model=UsageView,
    responses={
        403: {"description": "operator access required"},
        422: {"description": "a bad day, group_by or sources value"},
    },
)
def get_usage_view(
    from_: date | None = Query(None, alias="from", description="first budget day (default: six days before `to`)"),
    to: date | None = Query(None, description="last budget day (default: today, budget timezone)"),
    group_by: str | None = Query(None, description="comma list of day, request_type, priority_class, source"),
    sources: int | None = Query(None, ge=1, description="project the daily calls for this many sources (an estimate)"),
    current_user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> UsageView:
    """006 FR-TOKEN-4/5: token measurement and the paid-tier decision input, read-only. Numbers only (no prompt, reply or
    page text); the cost is computed only when unit prices are configured; it states measurements, never a recommendation."""
    today = budget_day(datetime.now(timezone.utc), ZoneInfo(settings.llm_budget_timezone))
    last = to or today
    first = from_ or llm_usage.default_window(last)[0]
    if first > last:
        raise HTTPException(status_code=422, detail="`from` must not be after `to`")
    groups = [g.strip() for g in group_by.split(",") if g.strip()] if group_by else None
    if groups is not None and (not groups or any(g not in llm_usage.GROUPS for g in groups)):
        raise HTTPException(
            status_code=422, detail="group_by must list: " + ", ".join(llm_usage.GROUPS)
        )
    return UsageView(**llm_usage.build_report(db, from_=first, to=last, group_by=groups, sources=sources))


@router.get("/monitoring/runs", response_model=list[MonitoringRunRead])
def list_monitoring_runs(
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MonitoringRunRead]:
    return [MonitoringRunRead.model_validate(run) for run in monitoring_repo.list_runs(db, limit=limit)]


@router.get(
    "/monitoring/runs/{run_id}",
    response_model=MonitoringRunDetail,
    responses={
        403: {"description": "operator access required"},
        404: {"description": "run_id not found"},
    },
)
def get_monitoring_run(
    run_id: uuid.UUID,
    current_user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> MonitoringRunDetail:
    run = monitoring_repo.get_run(db, run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Monitoring run not found")
    detail = MonitoringRunDetail.model_validate(run)
    detail.source_outcomes = [
        SourceFetchLogRead.model_validate(log) for log in monitoring_repo.get_fetch_logs_for_run(db, run_id)
    ]
    return detail


@router.post(
    "/monitoring/runs",
    response_model=MonitoringRunRead,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        403: {"description": "operator access required"},
        409: {"description": "a monitoring run is already in progress"},
    },
)
def trigger_monitoring_run(
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> MonitoringRunRead:
    run = monitoring_repo.create_run_if_none_running(db, MonitoringTrigger.MANUAL, actor_id=current_user.id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A monitoring run is already in progress")
    background_tasks.add_task(_execute_run, run.id)
    return MonitoringRunRead.model_validate(run)
