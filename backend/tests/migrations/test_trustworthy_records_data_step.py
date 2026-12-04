"""004 T496 (FR-VERIFY-5, FR-VERIFY-7, R-4, SC-001): the data steps of the trustworthy-records revision, on a fixture of
EXACTLY the production shape read on 2026-12-04.

57 scholarships; (verification, lifecycle) pairs (VERIFIED, VERIFIED) 44, (VERIFIED, UPDATED) 12,
(UNVERIFIED, NEWLY_DISCOVERED) 1; country values NULL 23, "Pakistan" 17, "Afghanistan" 2 and one each of fifteen others.
The functions take a connection, so the test passes the rolled-back test connection; the revision's own upgrade() and
downgrade() only call them. Needs the new tables, so it runs after the revision has been applied (CI migrates first)."""

import importlib.util
import uuid
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import text

from app.models.scholarship import LifecycleStatus, Scholarship, ScholarshipField, VerificationStatus

VERSIONS = Path(__file__).resolve().parents[2] / "migrations" / "versions"

COUNTRIES = (
    [None] * 23
    + ["Pakistan"] * 17
    + ["Afghanistan"] * 2
    + [
        "Azerbaijan", "China", "France", "Hungary", "Bangladesh", "usa", "USA", "Pakistan, UK", "Pakistan, Sri Lanka",
        "China, Pakistan", "Pakistan, Bangladesh", "USA, Pakistan", "OIC Least Developed Countries",
        "Commonwealth countries", "Central Asia",
    ]
)
PAIRS = (
    [(VerificationStatus.VERIFIED, LifecycleStatus.VERIFIED)] * 44
    + [(VerificationStatus.VERIFIED, LifecycleStatus.UPDATED)] * 12
    + [(VerificationStatus.UNVERIFIED, LifecycleStatus.NEWLY_DISCOVERED)]
)
BEFORE = Counter({("VERIFIED", "VERIFIED"): 44, ("VERIFIED", "UPDATED"): 12, ("UNVERIFIED", "NEWLY_DISCOVERED"): 1})
AFTER = Counter({("LISTED", "UNVERIFIED"): 44, ("LISTED", "UPDATED"): 12, ("UNVERIFIED", "NEWLY_DISCOVERED"): 1})
REASON = "meaning not confirmed: pre-004 prompt did not define country"


def _revision():
    paths = list(VERSIONS.glob("*_trustworthy_records.py"))
    assert len(paths) == 1
    spec = importlib.util.spec_from_file_location("trustworthy_records_revision", paths[0])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def shape(db_session_factory):
    assert len(COUNTRIES) == len(PAIRS) == 57
    session = db_session_factory()
    tag = uuid.uuid4().hex[:8]
    ids: list[uuid.UUID] = []
    for n, ((verification, lifecycle), country) in enumerate(zip(PAIRS, COUNTRIES)):
        row = Scholarship(
            name=f"Shape {tag} {n:02d}", official_scholarship_url="https://www.hec.gov.pk", country=country,
            verification_status=verification, lifecycle_status=lifecycle,
        )
        session.add(row)
        session.flush()
        ids.append(row.id)
    # two rows the migration must never touch
    untouched = []
    for lifecycle in (LifecycleStatus.UNVERIFIED, LifecycleStatus.VERIFIED):
        row = Scholarship(
            name=f"Conflicting {tag} {lifecycle.value}", official_scholarship_url="https://www.hec.gov.pk",
            verification_status=VerificationStatus.CONFLICTING, lifecycle_status=lifecycle,
        )
        session.add(row)
        session.flush()
        untouched.append((row.id, lifecycle.name))
    session.commit()
    yield session, ids, untouched
    session.close()


def _pairs(session, ids) -> Counter:
    rows = session.execute(
        text("SELECT verification_status, lifecycle_status FROM scholarships WHERE id = ANY(:ids)"), {"ids": ids}
    ).all()
    return Counter((v, lc) for v, lc in rows)


def _countries(session, ids) -> list:
    rows = session.execute(text("SELECT country FROM scholarships WHERE id = ANY(:ids) ORDER BY name"), {"ids": ids}).all()
    return [r[0] for r in rows]


def _raw_rows(session, ids):
    return session.execute(
        text(
            "SELECT s.country, f.value #>> '{}', f.value_status, f.evidence_snippet, f.source_id "
            "FROM scholarship_fields f JOIN scholarships s ON s.id = f.scholarship_id "
            "WHERE f.key = 'country_raw' AND f.scholarship_id = ANY(:ids)"
        ),
        {"ids": ids},
    ).all()


def test_the_fixture_is_the_production_shape(shape):
    session, ids, _ = shape
    assert len(ids) == 57
    assert _pairs(session, ids) == BEFORE
    assert sum(1 for c in _countries(session, ids) if c is None) == 23


def test_reclassify_moves_every_verified_row_to_listed_and_keeps_updated(shape):
    session, ids, _ = shape
    _revision().reclassify(session.connection())
    session.expire_all()

    assert _pairs(session, ids) == AFTER  # (LISTED, UNVERIFIED) 44, (LISTED, UPDATED) 12, (UNVERIFIED, NEWLY_DISCOVERED) 1
    saved = session.execute(
        text(
            "SELECT previous_verification_status, previous_lifecycle_status FROM verification_reclassification "
            "WHERE scholarship_id = ANY(:ids)"
        ),
        {"ids": ids},
    ).all()
    assert len(saved) == 56  # the 44 and the 12; the one UNVERIFIED row is not in the side table
    assert Counter((v, lc) for v, lc in saved) == Counter({("VERIFIED", "VERIFIED"): 44, ("VERIFIED", "UPDATED"): 12})
    # the 12 (VERIFIED, UPDATED) rows keep lifecycle `updated`: only their status changes
    assert session.execute(
        text(
            "SELECT count(*) FROM scholarships WHERE id = ANY(:ids) "
            "AND verification_status='LISTED' AND lifecycle_status='UPDATED'"
        ),
        {"ids": ids},
    ).scalar_one() == 12


def test_reclassify_never_touches_a_conflicting_row(shape):
    session, ids, untouched = shape
    _revision().reclassify(session.connection())
    session.expire_all()
    for scholarship_id, lifecycle_name in untouched:
        row = session.get(Scholarship, scholarship_id)
        assert row.verification_status == VerificationStatus.CONFLICTING and row.lifecycle_status.name == lifecycle_name
    assert session.execute(
        text("SELECT count(*) FROM verification_reclassification WHERE scholarship_id = ANY(:ids)"),
        {"ids": [i for i, _ in untouched]},
    ).scalar_one() == 0


def test_reclassify_is_idempotent(shape):
    session, ids, _ = shape
    revision = _revision()
    assert revision.reclassify(session.connection()) >= 56
    assert revision.reclassify(session.connection()) == 0  # a second run changes nothing
    session.expire_all()
    assert _pairs(session, ids) == AFTER
    assert session.execute(
        text("SELECT count(*) FROM verification_reclassification WHERE scholarship_id = ANY(:ids)"), {"ids": ids}
    ).scalar_one() == 56


def test_copy_country_raw_copies_34_verbatim_values_and_leaves_the_column_alone(shape):
    session, ids, _ = shape
    revision = _revision()
    before = _countries(session, ids)
    assert revision.copy_country_raw(session.connection()) >= 34
    session.expire_all()

    rows = _raw_rows(session, ids)
    assert len(rows) == 34  # 57 minus the 23 NULL
    for column_value, raw_value, value_status, reason, source_id in rows:
        assert raw_value == column_value  # verbatim, no normalisation ("usa" stays "usa")
        assert value_status == "unknown"
        assert reason == REASON
        assert source_id is None
    assert Counter(r[1] for r in rows) == Counter(c for c in before if c is not None)
    assert _countries(session, ids) == before  # scholarships.country is unchanged

    assert revision.copy_country_raw(session.connection()) == 0  # idempotent
    session.expire_all()
    assert len(_raw_rows(session, ids)) == 34


def test_legacy_values_are_not_mapped_into_a_countries_list(shape):
    session, ids, _ = shape
    _revision().copy_country_raw(session.connection())
    assert session.execute(
        text(
            "SELECT count(*) FROM scholarship_fields WHERE key IN ('countries', 'country_groups') "
            "AND scholarship_id = ANY(:ids)"
        ),
        {"ids": ids},
    ).scalar_one() == 0


def test_restore_returns_the_three_pair_counts_and_removes_only_the_migrations_country_raw_rows(shape):
    session, ids, _ = shape
    revision = _revision()
    revision.reclassify(session.connection())
    revision.copy_country_raw(session.connection())
    # a country_raw row someone else wrote must survive the downgrade
    session.add(
        ScholarshipField(
            scholarship_id=ids[0], key="country_raw", value="elsewhere", value_status="known", confidence="inferred",
            evidence_snippet="a real quote",
        )
    )
    session.commit()
    before_countries = _countries(session, ids)

    assert revision.restore(session.connection()) == 56
    session.expire_all()

    assert _pairs(session, ids) == BEFORE  # 44, 12, 1 again
    assert _countries(session, ids) == before_countries
    remaining = _raw_rows(session, ids)
    assert [r[3] for r in remaining] == ["a real quote"]  # only the migration's 34 rows are gone
