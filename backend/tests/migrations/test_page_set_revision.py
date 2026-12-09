"""006 T636 (FR-PAGES-3, FR-PAGES-4, FR-PAGES-7): the B2 revision `<rev-B2>_page_set`.

Static checks of the revision file (no connection) plus a read-only inspection of the migrated test database. The
upgrade / downgrade round trip itself is run against the throw-away database by the batch checkpoint."""

import ast
import importlib.util
import re
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

BACKEND = Path(__file__).resolve().parents[2]
VERSIONS = BACKEND / "migrations" / "versions"
PRIOR_HEAD = "c8e2a5f7d140"  # B1's llm_usage revision
ADDED_COLUMNS = [
    ("funding_details", "evidence_url"),
    ("record_confirmation", "page_set_fingerprint"),
    ("record_confirmation", "pages_fetched"),
    ("record_confirmation", "pages_skipped"),
    ("requirements", "evidence_url"),
    ("scholarship_fields", "evidence_url"),
]
RECORD_PAGE_COLUMNS = {
    "id", "scholarship_id", "url", "role", "position", "fingerprint", "truncated", "outcome", "fetched_at", "created_at",
}


def _path() -> Path:
    paths = list(VERSIONS.glob("*_page_set.py"))
    assert len(paths) == 1, "expected exactly one '*_page_set.py' revision"
    return paths[0]


def _module():
    spec = importlib.util.spec_from_file_location("page_set_revision", _path())
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _function_source(name: str) -> str:
    source = _path().read_text(encoding="utf-8")
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(source, node)
    raise AssertionError(f"{name} not found")


def test_revision_chains_from_the_b1_head_in_one_linear_chain():
    module = _module()
    assert module.down_revision == PRIOR_HEAD
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    script = ScriptDirectory.from_config(config)
    heads = script.get_heads()
    assert len(heads) == 1
    assert module.revision in {rev.revision for rev in script.walk_revisions(base="base", head=heads[0])}


def test_upgrade_is_additive_one_table_and_six_nullable_columns():
    up = _function_source("upgrade")
    assert re.findall(r"create_table\(\s*['\"](\w+)['\"]", up) == ["record_page"]
    added = re.findall(r"add_column\(\s*['\"](\w+)['\"]\s*,\s*sa\.Column\(\s*['\"](\w+)['\"]", up)
    assert sorted(added) == ADDED_COLUMNS
    for forbidden in ("drop_", "alter_column", "execute", "GRANT"):
        assert forbidden not in up, forbidden


def test_downgrade_drops_only_what_upgrade_created():
    down = _function_source("downgrade")
    assert re.findall(r"drop_table\(\s*['\"](\w+)['\"]", down) == ["record_page"]
    assert sorted(re.findall(r"drop_column\(\s*['\"](\w+)['\"]\s*,\s*['\"](\w+)['\"]", down)) == ADDED_COLUMNS
    assert "execute" not in down


def test_migrated_database_has_record_page(db_session_factory):
    session = db_session_factory()
    inspector = inspect(session.connection())
    columns = {c["name"]: c for c in inspector.get_columns("record_page")}
    assert set(columns) == RECORD_PAGE_COLUMNS
    assert {n for n, c in columns.items() if c["nullable"]} == {"fingerprint", "fetched_at"}
    [fk] = inspector.get_foreign_keys("record_page")
    assert fk["referred_table"] == "scholarships" and fk["options"].get("ondelete") == "CASCADE"
    uniques = [u["column_names"] for u in inspector.get_unique_constraints("record_page")]
    assert ["scholarship_id", "url"] in uniques
    assert "ix_record_page_scholarship_position" in {i["name"] for i in inspector.get_indexes("record_page")}
    session.close()


def test_migrated_database_has_the_new_nullable_columns_and_keeps_the_old_fingerprint(db_session_factory):
    session = db_session_factory()
    inspector = inspect(session.connection())
    for table, column in ADDED_COLUMNS:
        columns = {c["name"]: c for c in inspector.get_columns(table)}
        assert columns[column]["nullable"] is True, (table, column)  # existing rows keep their values, the new one is NULL
    assert "page_fingerprint" in {c["name"] for c in inspector.get_columns("record_confirmation")}
    session.close()
