"""006 T610 (FR-TOKEN-1, FR-TOKEN-3, FR-PROC-1, FR-PROC-3, SC-005): usage rows written from the real entry points.

Each test starts at an entry point (a route, the scheduler tick, the confirmation CLI `main`) with the REAL wrapper, the
REAL database gate and the REAL database recorder; only the provider client and the network are fakes. The fake provider
returns usage numbers like the Developer API does for generate (and none for embed)."""

import importlib
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.core import llm, llm_gate
from app.core.config import settings
from app.core.llm_gate import Priority, RequestType
from app.data.repositories import llm_budget_repo, source_repo
from app.models.llm_usage import LlmUsage
from app.schemas.qa import QaAnswer
from app.schemas.source import SourceRegistryCreate
from app.services import llm_usage as usage_service
from app.services.llm_budget import BudgetConfig, DbLlmGate

CLOCK_NOW = datetime(2030, 6, 5, 19, 0, tzinfo=timezone.utc)
USAGE = SimpleNamespace(prompt_token_count=1200, candidates_token_count=80, thoughts_token_count=300, total_token_count=1580)


def _clock() -> datetime:
    return CLOCK_NOW


class FakeModels:
    def __init__(self, reply_text: str = "ok") -> None:
        self.reply_text = reply_text
        self.generate_calls = 0
        self.embed_calls = 0

    def generate_content(self, *, model, contents, config=None):
        self.generate_calls += 1
        return SimpleNamespace(text=self.reply_text, usage_metadata=USAGE)

    def embed_content(self, *, model, contents, config=None):
        self.embed_calls += 1
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1] * 768) for _ in contents])  # no usage on embeds


@pytest.fixture
def real_gate(db_session_factory, monkeypatch):
    """The real gate and recorder on the test connection, with a fixed clock, and a fake provider client."""
    models = FakeModels()
    config = BudgetConfig.from_settings(settings)
    llm_gate.install_gate(DbLlmGate(config, session_factory=db_session_factory, clock=_clock))
    llm_gate.install_usage_recorder(usage_service.DbUsageRecorder(config.tz, session_factory=db_session_factory, clock=_clock))
    monkeypatch.setattr(llm, "get_gemini_client", lambda: SimpleNamespace(models=models))
    yield SimpleNamespace(models=models, config=config, factory=db_session_factory)
    llm_gate.install_gate(None)
    llm_gate.install_usage_recorder(None)


def _usage_rows(factory) -> list[LlmUsage]:
    session = factory()
    try:
        return list(session.query(LlmUsage).order_by(LlmUsage.at, LlmUsage.id))
    finally:
        session.close()


def _day(config):
    from app.core.budget_day import budget_day

    return budget_day(CLOCK_NOW, config.tz)


class Collecting:
    """An in-memory recorder. A route runs in another thread on the test's single shared connection, and its own session
    closing rolls back the savepoint the database recorder just released, so the route-level test collects the records in
    memory; the database write path is covered by every other test of this file (production uses separate connections)."""

    def __init__(self) -> None:
        self.records: list = []

    def record(self, record) -> None:
        self.records.append(record)


def test_qa_route_reports_a_user_facing_record_with_no_source(real_gate, authed_user, monkeypatch):
    def answer(question, scholarship_id, record_status=None):
        text = llm.generate_text(question)
        return QaAnswer(answer_text=text, confidence="unknown")

    collector = Collecting()
    llm_gate.install_usage_recorder(collector)
    monkeypatch.setattr(importlib.import_module("app.api.qa"), "answer_question", answer)  # the module, not the package attribute
    response = authed_user["client"].post(
        f"/scholarships/{uuid.uuid4()}/qa", json={"question": "q"}, headers=authed_user["headers"]
    )
    assert response.status_code == 200
    [rec] = collector.records
    assert (rec.request_type, rec.priority_class, rec.source_id) == (RequestType.GENERATE, Priority.USER_FACING, None)
    assert (rec.input_tokens, rec.output_tokens, rec.thinking_tokens, rec.total_tokens, rec.measured) == (1200, 80, 300, 1580, True)
    assert rec.outcome == "ok"


def test_the_monitoring_tick_writes_monitoring_rows_with_the_checked_sources_id(real_gate, db_session_factory, monkeypatch):
    import app.data.repositories.db as db_mod
    from app.scheduling import scheduler as sched_mod
    from app.workflows.source_monitor import graph

    monkeypatch.setattr(db_mod, "SessionLocal", db_session_factory)
    monkeypatch.setattr(sched_mod, "_drain_classify_queue", lambda session: None)
    monkeypatch.setattr(sched_mod, "_drain_record_confirmation", lambda session: None)
    session = db_session_factory()
    source = source_repo.upsert_source_by_domain(
        session,
        SourceRegistryCreate(
            name="Usage Tick Source", source_type="gov", official_status="official",
            domain=f"usage-tick-{uuid.uuid4().hex[:8]}.example.org", access_method="web", discovery_role=True,
            reliability_level="high", status="active", update_frequency="weekly",
        ),
    )
    session.commit()
    checked: list = []

    def fake_fetch_and_extract(db, source_id, url=None, **kwargs):
        checked.append(source_id)
        llm.generate_text("tick extraction")  # a real provider call through the real wrapper and gate
        return SimpleNamespace(status="unchanged")

    monkeypatch.setattr(graph, "fetch_and_extract_listing", fake_fetch_and_extract)
    sched_mod._run_scheduled_monitor()
    assert source.id in checked
    rows = [r for r in _usage_rows(real_gate.factory) if r.source_id == source.id]
    assert len(rows) == 1
    assert (rows[0].request_type, rows[0].priority_class, rows[0].measured) == ("generate", "monitoring", True)


def test_the_confirmation_cli_writes_backfill_rows_for_generate_and_embed(real_gate, session_for_world, monkeypatch, capsys):
    import app.data.repositories.db as db_mod
    from app.services import record_confirmation as rc
    from tests.services.confirmation_world import World

    monkeypatch.setattr(db_mod, "SessionLocal", real_gate.factory)
    world = World(session_for_world, monkeypatch, records=1)
    # the World installs a recording gate; this test needs the real gate and recorder installed by the fixture
    llm_gate.install_gate(DbLlmGate(real_gate.config, session_factory=real_gate.factory, clock=_clock))
    real = world.client.generate_content

    def with_usage(**kwargs):
        reply = real(**kwargs)
        reply.usage_metadata = USAGE
        return reply

    world.client.generate_content = with_usage
    monkeypatch.setattr(rc, "fetch_url", world.fetch)
    monkeypatch.setattr(rc, "_sleep", world.sleep)
    monkeypatch.setattr(rc, "_install_gate", lambda: None)
    assert rc.main(["run"]) == 0
    rows = _usage_rows(real_gate.factory)
    generate = [r for r in rows if r.request_type == "generate"]
    embed = [r for r in rows if r.request_type == "embed"]
    assert generate and embed
    assert all(r.priority_class == "backfill" and r.measured for r in generate)
    assert all(r.priority_class == "backfill" and r.input_tokens is None and r.measured is False and r.input_chars for r in embed)
    capsys.readouterr()


def test_a_call_refused_by_the_gate_writes_no_row_and_the_route_answers_503(real_gate, authed_user, monkeypatch):
    tight = BudgetConfig(
        allowance={RequestType.GENERATE: 1, RequestType.EMBED: None}, reserve=0, offsets=real_gate.config.offsets,
        backfill_share=real_gate.config.backfill_share, tz=real_gate.config.tz, default_pause_seconds=900,
    )
    llm_gate.install_gate(DbLlmGate(tight, session_factory=real_gate.factory, clock=_clock))
    collector = Collecting()
    llm_gate.install_usage_recorder(collector)
    llm_gate.get_gate().acquire(RequestType.GENERATE, Priority.USER_FACING)  # spends the only request of the day

    def answer(question, scholarship_id, record_status=None):
        return QaAnswer(answer_text=llm.generate_text(question), confidence="unknown")

    monkeypatch.setattr(importlib.import_module("app.api.qa"), "answer_question", answer)  # the module, not the package attribute
    response = authed_user["client"].post(
        f"/scholarships/{uuid.uuid4()}/qa", json={"question": "q"}, headers=authed_user["headers"]
    )
    assert response.status_code == 503 and "retry-after" in {k.lower() for k in response.headers}
    assert real_gate.models.generate_calls == 0
    assert collector.records == [] and _usage_rows(real_gate.factory) == []


def test_rows_per_class_equal_the_ledgers_allowed_count_for_the_day(real_gate):
    from app.core.llm_gate import llm_priority

    with llm_priority(Priority.USER_FACING):
        llm.generate_text("a")
        llm.generate_text("b")
    with llm_priority(Priority.BACKFILL):
        llm.generate_text("c")
        llm.embed_texts(["x", "y"])
    session = real_gate.factory()
    day = _day(real_gate.config)
    ledger = {rt: llm_budget_repo.sums_by_class(session, day, rt, "allowed") for rt in ("generate", "embed")}
    session.close()
    rows = _usage_rows(real_gate.factory)
    for rt in ("generate", "embed"):
        for cls in ("user_facing", "backfill", "monitoring", "validation"):
            expected = ledger[rt].get(cls, 0)
            actual = sum(1 for r in rows if r.request_type == rt and r.priority_class == cls)
            assert actual == expected, (rt, cls)
    assert real_gate.models.generate_calls == 3 and real_gate.models.embed_calls == 1


def test_every_gate_installation_under_app_also_installs_the_usage_recorder():
    """FR-PROC-1: a CLI or start-up path that installs a gate and forgets the recorder would silently stop measuring."""
    import ast
    from pathlib import Path

    app_dir = Path(__file__).resolve().parents[2] / "app"
    offenders = []
    for path in app_dir.rglob("*.py"):
        if path.name == "llm_gate.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            calls = [c for c in ast.walk(fn) if isinstance(c, ast.Call)]
            names = {c.func.id if isinstance(c.func, ast.Name) else getattr(c.func, "attr", "") for c in calls}
            installs = [
                c for c in calls
                if (getattr(c.func, "id", "") == "install_gate") and not (c.args and isinstance(c.args[0], ast.Constant) and c.args[0].value is None)
            ]
            if installs and not ({"install_usage_recorder", "install_db_usage_recorder"} & names):
                offenders.append(f"{path.relative_to(app_dir)}::{fn.name}")
    assert offenders == [], offenders


@pytest.fixture
def session_for_world(db_session_factory):
    session = db_session_factory()
    yield session
    session.close()
    from tests.services.confirmation_world import close_world

    close_world()
