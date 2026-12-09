"""006 T604/T605 (FR-TOKEN-1, FR-TOKEN-6): the B1 revision `<rev-B1>_llm_usage`.

Static checks of the revision file (no connection) plus a read-only inspection of the migrated test database. The
upgrade / downgrade round trip itself is run against the throw-away database by the batch checkpoint (see tasks.md B1)."""

import ast
import importlib.util
import re
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

BACKEND = Path(__file__).resolve().parents[2]
VERSIONS = BACKEND / "migrations" / "versions"
PRIOR_HEAD = "d7f3a1b8c906"  # 004's trustworthy-records revision, the head on `5f6b5da` (read with `alembic heads`)
COLUMNS = {
    "id", "at", "budget_day", "request_type", "priority_class", "source_id", "model", "input_tokens",
    "output_tokens", "thinking_tokens", "total_tokens", "input_chars", "measured", "outcome",
}
NULLABLE = {"source_id", "model", "input_tokens", "output_tokens", "thinking_tokens", "total_tokens", "input_chars"}


def _path() -> Path:
    paths = list(VERSIONS.glob("*_llm_usage.py"))
    assert len(paths) == 1, "expected exactly one '*_llm_usage.py' revision"
    return paths[0]


def _module():
    spec = importlib.util.spec_from_file_location("llm_usage_revision", _path())
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _function_source(name: str) -> str:
    source = _path().read_text(encoding="utf-8")
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(source, node)
    raise AssertionError(f"{name} not found")


def test_revision_chains_from_the_004_head_and_is_the_only_head():
    module = _module()
    assert module.down_revision == PRIOR_HEAD
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    script = ScriptDirectory.from_config(config)
    heads = script.get_heads()
    assert len(heads) == 1  # one linear chain
    assert module.revision in {rev.revision for rev in script.walk_revisions(base="base", head=heads[0])}


def test_header_states_additive_only_and_the_apply_order():
    text = _path().read_text(encoding="utf-8").lower()
    for fragment in ("additive only", "owner", "role script", "no page text", "no prompt"):
        assert fragment in text, fragment


def test_upgrade_creates_only_llm_usage_and_its_two_indexes():
    up = _function_source("upgrade")
    assert re.findall(r"create_table\(\s*['\"](\w+)['\"]", up) == ["llm_usage"]
    assert sorted(re.findall(r"create_index\(\s*['\"](\w+)['\"]", up)) == ["ix_llm_usage_day", "ix_llm_usage_source_day"]
    assert "add_column" not in up and "alter_column" not in up and "drop_" not in up


def test_downgrade_drops_only_what_upgrade_created():
    down = _function_source("downgrade")
    assert re.findall(r"drop_table\(\s*['\"](\w+)['\"]", down) == ["llm_usage"]
    assert sorted(re.findall(r"drop_index\(\s*['\"](\w+)['\"]", down)) == ["ix_llm_usage_day", "ix_llm_usage_source_day"]
    assert "drop_column" not in down and "execute" not in down


def test_migrated_database_has_the_table_with_the_data_model_columns(db_session_factory):
    session = db_session_factory()
    inspector = inspect(session.connection())
    columns = {c["name"]: c for c in inspector.get_columns("llm_usage")}
    assert set(columns) == COLUMNS
    for name in NULLABLE:
        assert columns[name]["nullable"] is True, name
    for name in COLUMNS - NULLABLE:
        assert columns[name]["nullable"] is False, name
    assert {ix["name"] for ix in inspector.get_indexes("llm_usage")} >= {"ix_llm_usage_day", "ix_llm_usage_source_day"}
    [fk] = [f for f in inspector.get_foreign_keys("llm_usage") if f["constrained_columns"] == ["source_id"]]
    assert fk["referred_table"] == "source_registry" and fk["options"].get("ondelete") == "SET NULL"
    session.close()


def test_no_text_column_exists(db_session_factory):
    session = db_session_factory()
    columns = {c["name"]: c for c in inspect(session.connection()).get_columns("llm_usage")}
    texty = [n for n, c in columns.items() if c["type"].__class__.__name__ in {"TEXT", "JSONB", "JSON"}]
    assert texty == []  # FR-TOKEN-1: no prompt, response or page text can be stored
    session.close()
