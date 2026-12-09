"""page set: the pages of a record's official page set, and which page each fact's quote came from

Revision ID: a4f19c6b2e87
Revises: c8e2a5f7d140
Create Date: 2026-12-10 12:00:00.000000

006 source coverage at scale, batch B2 (data-model.md B2), hand-written. ONE new table, `record_page`, with its unique
constraint and index, and six NULLABLE columns: `evidence_url` on `scholarship_fields`, `requirements` and
`funding_details`; `page_set_fingerprint`, `pages_fetched` and `pages_skipped` on `record_confirmation`. Additive only:
there is no data step, existing rows keep their values and 004's `page_fingerprint` is untouched.

Apply as the OWNER role over the direct URL, then re-run the role script (docs/operations-hardening.md section 14): the
app role needs SELECT, INSERT, UPDATE and DELETE on `record_page`. No GRANT here. Roll the code back first, then
`alembic downgrade -1`, which only drops what is listed above.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'a4f19c6b2e87'
down_revision: Union[str, Sequence[str], None] = 'c8e2a5f7d140'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'record_page',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('scholarship_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('url', sa.Text(), nullable=False),
        sa.Column('role', sa.String(length=16), nullable=False),
        sa.Column('position', sa.SmallInteger(), nullable=False),
        sa.Column('fingerprint', sa.String(length=64), nullable=True),
        sa.Column('truncated', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('outcome', sa.String(length=24), nullable=False),
        sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['scholarship_id'], ['scholarships.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('scholarship_id', 'url', name='uq_record_page_scholarship_url'),
    )
    op.create_index('ix_record_page_scholarship_position', 'record_page', ['scholarship_id', 'position'], unique=False)
    op.add_column('scholarship_fields', sa.Column('evidence_url', sa.Text(), nullable=True))
    op.add_column('requirements', sa.Column('evidence_url', sa.Text(), nullable=True))
    op.add_column('funding_details', sa.Column('evidence_url', sa.Text(), nullable=True))
    op.add_column('record_confirmation', sa.Column('page_set_fingerprint', sa.String(length=64), nullable=True))
    op.add_column('record_confirmation', sa.Column('pages_fetched', sa.SmallInteger(), nullable=True))
    op.add_column('record_confirmation', sa.Column('pages_skipped', sa.SmallInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column('record_confirmation', 'pages_skipped')
    op.drop_column('record_confirmation', 'pages_fetched')
    op.drop_column('record_confirmation', 'page_set_fingerprint')
    op.drop_column('funding_details', 'evidence_url')
    op.drop_column('requirements', 'evidence_url')
    op.drop_column('scholarship_fields', 'evidence_url')
    op.drop_index('ix_record_page_scholarship_position', table_name='record_page')
    op.drop_table('record_page')
