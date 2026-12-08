"""006 T604 (FR-TOKEN-3, SC-005): measurement observes, it never gates.

1. The pure admission decision table is pinned by a hash taken from the pre-006 code (128 cells: both request types, the
   four classes, eight allowed totals, backfill count 0 and 6), so any change to the ladder or the reserve fails here.
2. The database gate admits and counts exactly the same with a usage recorder installed and without one.
3. Static: the gate module never imports the usage module, and the core usage module imports no database code."""

import ast
import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.core import llm_gate
from app.core.llm_gate import Priority, RequestType
from app.data.repositories import llm_budget_repo
from app.services.llm_budget import BudgetConfig, DbLlmGate, decide

APP = Path(__file__).resolve().parents[2] / "app"
PRE_006_TABLE_SHA256 = "dbbb27dcf9ca03e0d6802b2db35b478b6a47e2f2d31fb6dd63536b61a3cc06e7"
CONFIG = BudgetConfig(
    allowance={RequestType.GENERATE: 20, RequestType.EMBED: None},
    reserve=8,
    offsets={Priority.BACKFILL: 0, Priority.MONITORING: 2, Priority.VALIDATION: 4},
    backfill_share=6,
    tz=ZoneInfo("America/Los_Angeles"),
    default_pause_seconds=900,
)


class NullRecorder:
    def __init__(self) -> None:
        self.records: list = []

    def record(self, record) -> None:
        self.records.append(record)


@pytest.fixture(autouse=True)
def _reset():
    yield
    llm_gate.install_usage_recorder(None)


def _table() -> str:
    now = datetime(2026, 12, 8, 18, 0, tzinfo=timezone.utc)
    lines = []
    for request_type in (RequestType.GENERATE, RequestType.EMBED):
        for priority in Priority:
            for total in (0, 8, 9, 10, 11, 12, 19, 20):
                for backfill in (0, 6):
                    d = decide(CONFIG, request_type, priority, allowed_total=total, backfill_allowed=backfill, paused_until=None, now=now)
                    lines.append(repr((request_type.value, priority.value, total, backfill, d.admit, d.event, d.reason)) + ",")
    assert len(lines) == 128
    return "\n".join(lines)


def test_the_decision_table_is_the_pre_006_table():
    assert hashlib.sha256(_table().encode()).hexdigest() == PRE_006_TABLE_SHA256


def test_the_decision_table_is_the_same_with_a_recorder_installed():
    llm_gate.install_usage_recorder(NullRecorder())
    assert hashlib.sha256(_table().encode()).hexdigest() == PRE_006_TABLE_SHA256


def _run_sequence(db_session_factory, day_start: datetime):
    gate = DbLlmGate(CONFIG, session_factory=db_session_factory, clock=lambda: day_start)
    outcome = []
    plan = [Priority.USER_FACING] * 3 + [Priority.MONITORING] * 8 + [Priority.BACKFILL] * 8 + [Priority.VALIDATION] * 4 + [Priority.USER_FACING] * 4
    for priority in plan:
        try:
            gate.acquire(RequestType.GENERATE, priority)
            outcome.append((priority.value, "admitted"))
        except llm_gate.LlmError as exc:
            outcome.append((priority.value, type(exc).__name__))
    session = db_session_factory()
    day = day_start.astimezone(CONFIG.tz).date()
    counts = llm_budget_repo.day_counts(session, day)
    session.close()
    return outcome, dict(counts)


def test_the_database_gate_decides_and_counts_the_same_with_and_without_a_recorder(db_session_factory):
    base = datetime(2030, 3, 5, 20, 0, tzinfo=timezone.utc)  # a far-future budget day: no other test writes it
    llm_gate.install_usage_recorder(None)
    without = _run_sequence(db_session_factory, base)
    llm_gate.install_usage_recorder(NullRecorder())
    with_recorder = _run_sequence(db_session_factory, base + timedelta(days=1))
    assert without == with_recorder
    assert any(kind == "admitted" for _, kind in without[0]) and any(kind != "admitted" for _, kind in without[0])


def _imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_the_budget_service_does_not_import_the_usage_module():
    assert not {n for n in _imports(APP / "services" / "llm_budget.py") if "llm_usage" in n}


def test_the_core_usage_module_imports_no_database_code():
    imported = _imports(APP / "core" / "llm_usage.py")
    forbidden = ("sqlalchemy", "app.data", "app.models", "app.services", "psycopg")
    assert not [n for n in imported if n.startswith(forbidden)], imported


def test_the_gate_registry_does_not_import_the_usage_module():
    assert not {n for n in _imports(APP / "core" / "llm_gate.py") if n.startswith("app.core.llm_usage")}
