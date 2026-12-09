"""006 T-priv (FR-TOKEN-6, FR-GOV-2, SC-020): the app role holds exactly the grants of data-model.md on the 006 tables.

Read-only: `has_table_privilege` for the role `scholarship_app`, asked on the owner connection; nothing is written.
Extended by every batch with its own tables. The role script must have been re-run after the migrations (runbook
section 14), as CI does."""

import pytest
from sqlalchemy import text

APP_ROLE = "scholarship_app"
PRIVILEGES = ("SELECT", "INSERT", "UPDATE", "DELETE")

# table -> the privileges the app role must hold (and, for the others, must NOT hold)
EXPECTED = {
    "llm_usage": {"SELECT", "INSERT", "DELETE"},  # B1: no UPDATE (a usage row is never edited)
    "record_page": {"SELECT", "INSERT", "UPDATE", "DELETE"},  # B2: a record's page set is replaced on every run
}


def _has(session, table: str, privilege: str) -> bool:
    return bool(
        session.execute(
            text("SELECT has_table_privilege(:role, :table, :priv)"),
            {"role": APP_ROLE, "table": table, "priv": privilege},
        ).scalar()
    )


@pytest.mark.parametrize("table", sorted(EXPECTED))
def test_the_app_role_has_exactly_the_documented_privileges(db_session_factory, table):
    session = db_session_factory()
    if not session.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": APP_ROLE}).first():
        pytest.skip("the app role does not exist in this database")
    held = {p for p in PRIVILEGES if _has(session, table, p)}
    assert held == EXPECTED[table], (table, held)
    session.close()


def test_the_app_role_has_no_ddl_on_the_schema(db_session_factory):
    session = db_session_factory()
    if not session.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": APP_ROLE}).first():
        pytest.skip("the app role does not exist in this database")
    assert not session.execute(text("SELECT has_schema_privilege(:r, 'public', 'CREATE')"), {"r": APP_ROLE}).scalar()
    session.close()
