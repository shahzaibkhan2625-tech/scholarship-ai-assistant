"""004 T495 (FR-VERIFY-5, plan "Migration statement"): static checks of the trustworthy-records revision file.

No database connection. The revision is the ONE revision of feature 004: three tables, four columns, and the data
step (reclassification and the country copy) as importable functions."""

import ast
import importlib.util
import re
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND = Path(__file__).resolve().parents[2]
VERSIONS = BACKEND / "migrations" / "versions"
PRIOR_HEAD = "b4e7a91c3d52"  # 003's quota-governance revision (confirmed with the read-only `alembic heads`)
TABLES = ["record_confirmation", "scholarship_merges", "verification_reclassification"]
COLUMNS = [
    ("funding_details", "evidence_snippet"),
    ("matches", "profile_fingerprint"),
    ("monitoring_runs", "alerts_dropped"),
    ("requirements", "evidence_snippet"),
]


def _path() -> Path:
    paths = list(VERSIONS.glob("*_trustworthy_records.py"))
    assert len(paths) == 1, "expected exactly one '*_trustworthy_records.py' revision"
    return paths[0]


def _module():
    spec = importlib.util.spec_from_file_location("trustworthy_records_revision", _path())
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _function_source(name: str) -> str:
    source = _path().read_text(encoding="utf-8")
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(source, node)
    raise AssertionError(f"{name} not found")


def test_revision_chains_from_the_003_head_and_is_the_only_head():
    module = _module()
    assert module.down_revision == PRIOR_HEAD
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    script = ScriptDirectory.from_config(config)
    heads = script.get_heads()
    assert len(heads) == 1  # one linear chain
    assert module.revision in {rev.revision for rev in script.walk_revisions(base="base", head=heads[0])}


def test_header_states_the_apply_and_rollback_order():
    text = _path().read_text(encoding="utf-8").lower()
    for fragment in (
        "additive except the data step",
        "owner",
        "re-run the role script",
        "back to back",
        "alembic downgrade -1",
    ):
        assert fragment in text, fragment


def test_upgrade_creates_exactly_three_tables_and_four_columns():
    up = _function_source("upgrade")
    assert sorted(re.findall(r"create_table\(\s*['\"](\w+)['\"]", up)) == TABLES
    assert sorted(re.findall(r"add_column\(\s*['\"](\w+)['\"]\s*,\s*sa\.Column\(\s*['\"](\w+)['\"]", up)) == COLUMNS
    for forbidden in ["drop_", "alter_column", "CheckConstraint", "GRANT", "ALTER TABLE", "ALTER TYPE"]:
        assert forbidden not in up, forbidden


def test_upgrade_runs_the_data_steps_after_the_schema_in_the_stated_order():
    up = _function_source("upgrade")
    last_schema = max(up.rindex("create_table("), up.rindex("add_column("))
    assert last_schema < up.index("reclassify(") < up.index("copy_country_raw(")
    reclassify = _function_source("reclassify")
    order = [reclassify.index(marker) for marker in ("INSERT INTO verification_reclassification", "SET verification_status", "SET lifecycle_status")]
    assert order == sorted(order), "side-table copy, then status update, then lifecycle update"


def test_no_column_ddl_on_scholarships_and_no_grant_anywhere():
    for name in ("upgrade", "downgrade", "reclassify", "copy_country_raw", "restore"):
        code = _function_source(name)
        assert "GRANT" not in code.upper(), name
        assert not re.search(r"(alter_column|add_column|drop_column)\(\s*['\"]scholarships['\"]", code), name


def test_the_data_steps_are_importable_functions():
    module = _module()
    for name in ("reclassify", "copy_country_raw", "restore", "COUNTRY_RAW_REASON"):
        assert hasattr(module, name), name
    assert "meaning not confirmed: pre-004 prompt did not define country" == module.COUNTRY_RAW_REASON


def test_downgrade_restores_then_drops_only_what_upgrade_created():
    down = _function_source("downgrade")
    assert down.index("restore(") < down.index("drop_table(")
    assert sorted(re.findall(r"drop_table\(\s*['\"](\w+)['\"]", down)) == TABLES
    assert sorted(re.findall(r"drop_column\(\s*['\"](\w+)['\"]\s*,\s*['\"](\w+)['\"]", down)) == COLUMNS
