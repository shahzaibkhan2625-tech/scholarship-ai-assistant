"""trustworthy records: listed status, confirmation state, merges, evidence columns

Revision ID: d7f3a1b8c906
Revises: b4e7a91c3d52
Create Date: 2026-12-04 12:00:00.000000

004 trustworthy scholarship records (ADR-0013, ADR-0017), hand-written. ONE revision for the whole feature: three new
tables (verification_reclassification, record_confirmation, scholarship_merges) and four new columns
(requirements.evidence_snippet, funding_details.evidence_snippet, matches.profile_fingerprint,
monitoring_runs.alerts_dropped), all nullable or defaulted. Additive except the data step: the data step rewrites
existing rows. Every `verified` record becomes `listed` (the old rows do not meet ADR-0013: none has a deadline or a
requirement), lifecycle `verified` becomes `unverified` (lifecycle `verified` requires verification_status
`verified`; the (verified, updated) rows keep lifecycle `updated`), and every non-null legacy `scholarships.country`
value is copied verbatim to a `country_raw` scholarship_fields row (decision R-4; the column itself is not changed).
No column DDL on `scholarships`: verification_status is VARCHAR(11), lifecycle_status VARCHAR(18), no CHECK constraint
(read-only check SQL 4, 2026-12-04). No GRANT.

Apply as the OWNER role over the direct URL, then re-run the role script (docs/operations-hardening.md sections 14 and
18) so the app role gets default privileges on the new tables. Deploy back to back with the new image: the code that
ran before 004 cannot read a `LISTED` status. Roll the code back only after `alembic downgrade -1`: it restores the
two status columns from verification_reclassification, removes the country_raw rows this revision wrote and drops what
it created. A record promoted to `verified` by the new code has no row in the side table and is left as it is.

The data steps are importable functions (reclassify, copy_country_raw, restore) so a test can run them on a
production-shaped fixture; upgrade() and downgrade() only call them.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'd7f3a1b8c906'
down_revision: Union[str, Sequence[str], None] = 'b4e7a91c3d52'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Marks the country_raw rows this revision wrote, so restore() removes exactly those. Stored in `evidence_snippet`
# (the generic scholarship_fields column that exists and is otherwise written only by the confirmation step for
# other keys); the reason is part of the decision R-4 record.
COUNTRY_RAW_REASON = "meaning not confirmed: pre-004 prompt did not define country"


def reclassify(connection) -> int:
    """Side-table copy, then `verified` -> `listed`, then lifecycle `verified` -> `unverified`. Idempotent. A
    `conflicting` row is never touched. Returns the number of rows whose verification_status changed."""
    connection.execute(sa.text(
        "INSERT INTO verification_reclassification (scholarship_id, previous_verification_status, previous_lifecycle_status) "
        "SELECT id, verification_status, lifecycle_status FROM scholarships "
        "WHERE verification_status <> 'CONFLICTING' AND (verification_status = 'VERIFIED' OR lifecycle_status = 'VERIFIED') "
        "ON CONFLICT DO NOTHING"
    ))
    changed = connection.execute(sa.text(
        "UPDATE scholarships SET verification_status = 'LISTED' WHERE verification_status = 'VERIFIED'"
    )).rowcount
    connection.execute(sa.text(
        "UPDATE scholarships SET lifecycle_status = 'UNVERIFIED' "
        "WHERE lifecycle_status = 'VERIFIED' AND verification_status <> 'CONFLICTING'"
    ))
    return changed


def copy_country_raw(connection) -> int:
    """Copy every non-null `scholarships.country` verbatim to a `country_raw` row (value_status `unknown`, the reason in
    `evidence_snippet`). `scholarships.country` is not changed and nothing is mapped. Idempotent. Returns rows added."""
    return connection.execute(
        sa.text(
            "INSERT INTO scholarship_fields (id, scholarship_id, key, value, value_status, confidence, evidence_snippet) "
            "SELECT gen_random_uuid(), s.id, 'country_raw', to_jsonb(s.country), 'unknown', 'unknown', :reason "
            "FROM scholarships s WHERE s.country IS NOT NULL "
            "AND NOT EXISTS (SELECT 1 FROM scholarship_fields f WHERE f.scholarship_id = s.id AND f.key = 'country_raw')"
        ),
        {"reason": COUNTRY_RAW_REASON},
    ).rowcount


def restore(connection) -> int:
    """Undo the data steps. Statuses come back from the side table, but only for rows still as the migration left them
    (`listed`; lifecycle `unverified`), so a later change is not overwritten. Removes the country_raw rows this revision
    wrote (by their reason text) and no other. Returns the number of rows whose verification_status was restored."""
    restored = connection.execute(sa.text(
        "UPDATE scholarships s SET verification_status = r.previous_verification_status "
        "FROM verification_reclassification r "
        "WHERE r.scholarship_id = s.id AND s.verification_status = 'LISTED' AND r.previous_verification_status = 'VERIFIED'"
    )).rowcount
    connection.execute(sa.text(
        "UPDATE scholarships s SET lifecycle_status = r.previous_lifecycle_status "
        "FROM verification_reclassification r "
        "WHERE r.scholarship_id = s.id AND r.previous_lifecycle_status = 'VERIFIED' AND s.lifecycle_status = 'UNVERIFIED'"
    ))
    connection.execute(
        sa.text("DELETE FROM scholarship_fields WHERE key = 'country_raw' AND evidence_snippet = :reason"),
        {"reason": COUNTRY_RAW_REASON},
    )
    return restored


def upgrade() -> None:
    """Upgrade schema, then run the data steps."""
    op.create_table(
        'verification_reclassification',
        sa.Column('scholarship_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('previous_verification_status', sa.String(length=11), nullable=False),
        sa.Column('previous_lifecycle_status', sa.String(length=18), nullable=False),
        sa.Column('migrated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['scholarship_id'], ['scholarships.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('scholarship_id'),
    )
    op.create_table(
        'record_confirmation',
        sa.Column('scholarship_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('state', sa.String(length=16), server_default='pending', nullable=False),
        sa.Column('official_page_url', sa.Text(), nullable=True),
        sa.Column('link_reason', sa.String(length=24), nullable=True),
        sa.Column('attempts', sa.Integer(), server_default='0', nullable=False),
        sa.Column('backoff_level', sa.Integer(), server_default='0', nullable=False),
        sa.Column('next_attempt_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_reason', sa.String(length=32), nullable=True),
        sa.Column('last_attempt_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('page_fingerprint', sa.String(length=64), nullable=True),
        sa.Column('truncated', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('deadline_kind', sa.String(length=16), nullable=True),
        sa.Column('eligibility_grounded_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['scholarship_id'], ['scholarships.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('scholarship_id'),
    )
    op.create_index('ix_record_confirmation_due', 'record_confirmation', ['state', 'next_attempt_at'], unique=False)
    op.create_table(
        'scholarship_merges',
        sa.Column('loser_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('survivor_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('merged_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('qdrant_repointed', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.ForeignKeyConstraint(['survivor_id'], ['scholarships.id']),
        sa.PrimaryKeyConstraint('loser_id'),
    )
    op.create_index('ix_scholarship_merges_survivor', 'scholarship_merges', ['survivor_id'], unique=False)
    op.add_column('requirements', sa.Column('evidence_snippet', sa.Text(), nullable=True))
    op.add_column('funding_details', sa.Column('evidence_snippet', sa.Text(), nullable=True))
    op.add_column('matches', sa.Column('profile_fingerprint', sa.String(length=64), nullable=True))
    op.add_column('monitoring_runs', sa.Column('alerts_dropped', sa.Integer(), server_default='0', nullable=False))

    bind = op.get_bind()
    reclassify(bind)
    copy_country_raw(bind)


def downgrade() -> None:
    """Restore the data steps from the side table, then drop what upgrade created."""
    restore(op.get_bind())
    op.drop_column('monitoring_runs', 'alerts_dropped')
    op.drop_column('matches', 'profile_fingerprint')
    op.drop_column('funding_details', 'evidence_snippet')
    op.drop_column('requirements', 'evidence_snippet')
    op.drop_index('ix_scholarship_merges_survivor', table_name='scholarship_merges')
    op.drop_table('scholarship_merges')
    op.drop_index('ix_record_confirmation_due', table_name='record_confirmation')
    op.drop_table('record_confirmation')
    op.drop_table('verification_reclassification')
