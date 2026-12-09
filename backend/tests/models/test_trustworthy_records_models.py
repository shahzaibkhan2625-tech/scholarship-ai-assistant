"""004 T494 (FR-VERIFY-2, data-model.md): static checks of the new enum value, tables and columns (no DB connection)."""

from sqlalchemy import Boolean, DateTime, Integer, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import UUID

from app.data.repositories.db import Base
from app.models import funding, match, merges, monitoring, record_confirmation, requirement, scholarship  # noqa: F401
from app.models.scholarship import VerificationStatus


def _table(name):
    assert name in Base.metadata.tables, f"table {name} is not registered with Base.metadata"
    return Base.metadata.tables[name]


def _type_name(column):
    return type(column.type)


def test_verification_status_has_the_four_values():
    assert {m.value for m in VerificationStatus} == {"verified", "listed", "unverified", "conflicting"}
    assert VerificationStatus.LISTED.value == "listed"


def test_the_status_enum_stays_a_non_native_string_column_that_fits_the_new_name():
    column = _table("scholarships").c.verification_status
    assert column.type.native_enum is False
    assert "LISTED" in column.type.enums  # stored by member NAME, 6 characters: fits VARCHAR(11) (production SQL 4)


def test_verification_reclassification_table():
    t = _table("verification_reclassification")
    assert [c.name for c in t.primary_key.columns] == ["scholarship_id"]
    assert isinstance(t.c.scholarship_id.type, UUID)
    [fk] = t.c.scholarship_id.foreign_keys
    assert fk.target_fullname == "scholarships.id" and fk.ondelete == "CASCADE"
    assert isinstance(t.c.previous_verification_status.type, String) and t.c.previous_verification_status.type.length == 11
    assert isinstance(t.c.previous_lifecycle_status.type, String) and t.c.previous_lifecycle_status.type.length == 18
    assert not t.c.previous_verification_status.nullable and not t.c.previous_lifecycle_status.nullable
    assert isinstance(t.c.migrated_at.type, DateTime) and t.c.migrated_at.type.timezone and not t.c.migrated_at.nullable
    assert t.c.migrated_at.server_default is not None


def test_record_confirmation_table():
    t = _table("record_confirmation")
    assert [c.name for c in t.primary_key.columns] == ["scholarship_id"]
    [fk] = t.c.scholarship_id.foreign_keys
    assert fk.target_fullname == "scholarships.id" and fk.ondelete == "CASCADE"
    expected = {
        "state": (String, 16, False),
        "official_page_url": (Text, None, True),
        "link_reason": (String, 24, True),
        "attempts": (Integer, None, False),
        "backoff_level": (Integer, None, False),
        "next_attempt_at": (DateTime, None, True),
        "last_reason": (String, 32, True),
        "last_attempt_at": (DateTime, None, True),
        "page_fingerprint": (String, 64, True),
        "truncated": (Boolean, None, False),
        "deadline_kind": (String, 16, True),
        "eligibility_grounded_count": (Integer, None, False),
        "confirmed_at": (DateTime, None, True),
        "created_at": (DateTime, None, False),
        "updated_at": (DateTime, None, False),
        # 006 B2 (data-model.md): the page set of the last run
        "page_set_fingerprint": (String, 64, True),
        "pages_fetched": (SmallInteger, None, True),
        "pages_skipped": (SmallInteger, None, True),
    }
    for name, (kind, length, nullable) in expected.items():
        column = t.c[name]
        assert isinstance(column.type, kind), name
        if length is not None:
            assert column.type.length == length, name
        assert column.nullable is nullable, name
    assert set(t.c.keys()) == set(expected) | {"scholarship_id"}
    for name in ("state", "attempts", "backoff_level", "truncated", "eligibility_grounded_count"):
        assert t.c[name].server_default is not None, f"{name} needs a server default"
    assert t.c.state.server_default.arg == "pending"
    assert {i.name for i in t.indexes} == {"ix_record_confirmation_due"}
    [index] = t.indexes
    assert [c.name for c in index.columns] == ["state", "next_attempt_at"]


def test_scholarship_merges_table():
    t = _table("scholarship_merges")
    assert [c.name for c in t.primary_key.columns] == ["loser_id"]
    assert not t.c.loser_id.foreign_keys  # the loser row is deleted, so it cannot be a foreign key
    [fk] = t.c.survivor_id.foreign_keys
    assert fk.target_fullname == "scholarships.id" and not t.c.survivor_id.nullable
    assert isinstance(t.c.merged_at.type, DateTime) and t.c.merged_at.server_default is not None
    assert isinstance(t.c.qdrant_repointed.type, Boolean) and not t.c.qdrant_repointed.nullable
    assert t.c.qdrant_repointed.server_default is not None
    assert {i.name for i in t.indexes} == {"ix_scholarship_merges_survivor"}
    assert set(t.c.keys()) == {"loser_id", "survivor_id", "merged_at", "qdrant_repointed"}


def test_the_four_new_columns():
    for table, name, kind, length, nullable in [
        ("requirements", "evidence_snippet", Text, None, True),
        ("funding_details", "evidence_snippet", Text, None, True),
        ("matches", "profile_fingerprint", String, 64, True),
        ("monitoring_runs", "alerts_dropped", Integer, None, False),
    ]:
        column = _table(table).c[name]
        assert isinstance(column.type, kind), (table, name)
        if length is not None:
            assert column.type.length == length
        assert column.nullable is nullable, (table, name)
    assert _table("monitoring_runs").c.alerts_dropped.server_default.arg == "0"
