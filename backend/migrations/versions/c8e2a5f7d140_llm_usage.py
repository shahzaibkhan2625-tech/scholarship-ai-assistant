"""llm usage: one row per provider call (tokens by request type, priority class and source)

Revision ID: c8e2a5f7d140
Revises: d7f3a1b8c906
Create Date: 2026-12-09 12:00:00.000000

006 source coverage at scale, batch B1 (token measurement, data-model.md B1), hand-written. ONE new table, `llm_usage`, and
its two indexes. Additive only: no existing table or column changes and there is no data step. The table holds numbers and
names only (the request type, the priority class, the model name and the token counts): no prompt, no reply, no page text,
no user data (FR-TOKEN-1). A number the provider did not return is NULL, never 0 (FR-TOKEN-2).

Apply as the OWNER role over the direct URL, then re-run the role script (docs/operations-hardening.md sections 14 and
18): the app role receives SELECT, INSERT, UPDATE and DELETE on every new table by default privilege, and the role script
then revokes UPDATE on `llm_usage` (a usage row is written once and never edited). No GRANT here. Roll the code back
first, then `alembic downgrade -1`, which only drops the two indexes and the table.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'c8e2a5f7d140'
down_revision: Union[str, Sequence[str], None] = 'd7f3a1b8c906'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'llm_usage',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('budget_day', sa.Date(), nullable=False),
        sa.Column('request_type', sa.String(length=16), nullable=False),
        sa.Column('priority_class', sa.String(length=24), nullable=False),
        sa.Column('source_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('model', sa.String(length=64), nullable=True),
        sa.Column('input_tokens', sa.Integer(), nullable=True),
        sa.Column('output_tokens', sa.Integer(), nullable=True),
        sa.Column('thinking_tokens', sa.Integer(), nullable=True),
        sa.Column('total_tokens', sa.Integer(), nullable=True),
        sa.Column('input_chars', sa.Integer(), nullable=True),
        sa.Column('measured', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('outcome', sa.String(length=24), server_default='ok', nullable=False),
        sa.ForeignKeyConstraint(['source_id'], ['source_registry.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_llm_usage_day', 'llm_usage', ['budget_day', 'request_type', 'priority_class'], unique=False)
    op.create_index('ix_llm_usage_source_day', 'llm_usage', ['source_id', 'budget_day'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_llm_usage_source_day', table_name='llm_usage')
    op.drop_index('ix_llm_usage_day', table_name='llm_usage')
    op.drop_table('llm_usage')
