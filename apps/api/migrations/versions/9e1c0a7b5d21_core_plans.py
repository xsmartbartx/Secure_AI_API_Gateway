"""core plans: the Gateway plan NEXORA Core gave each NEXORA organization

Billing moved to NEXORA Core (NEXORA ADR-0021). The legacy `subscriptions` and `stripe_events` tables are left in
place, unwritten, so existing rows stay readable.

Revision ID: 9e1c0a7b5d21
Revises: 9f3c2a71b5d4
Create Date: 2026-12-18 10:00:00.000000

"""
from typing import Sequence

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9e1c0a7b5d21'
down_revision: str | Sequence[str] | None = '9f3c2a71b5d4'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'core_plans',
        sa.Column('external_org_id', sa.String(), primary_key=True),
        sa.Column('plan', sa.String(), nullable=False),
        sa.Column('as_of', sa.BigInteger(), nullable=True),
        sa.Column('current_period_end', sa.DateTime(timezone=True), nullable=True),
        sa.Column('complimentary', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('core_plans')
