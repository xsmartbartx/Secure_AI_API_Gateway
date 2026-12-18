"""owner audit events

Revision ID: 9f3c2a71b5d4
Revises: 833e130fc835
Create Date: 2026-12-18 15:40:00.000000

"""
from typing import Sequence

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9f3c2a71b5d4'
down_revision: str | Sequence[str] | None = '833e130fc835'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'owner_audit_events',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('external_user_id', sa.String(), nullable=False),
        sa.Column('action', sa.String(), nullable=False),
        sa.Column('subject', sa.String(), nullable=True),
        sa.Column('org_id', sa.String(), nullable=True),
        sa.Column('ts', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_owner_audit_events_org_id'), 'owner_audit_events', ['org_id'], unique=False)
    op.create_index(op.f('ix_owner_audit_events_ts'), 'owner_audit_events', ['ts'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_owner_audit_events_ts'), table_name='owner_audit_events')
    op.drop_index(op.f('ix_owner_audit_events_org_id'), table_name='owner_audit_events')
    op.drop_table('owner_audit_events')
