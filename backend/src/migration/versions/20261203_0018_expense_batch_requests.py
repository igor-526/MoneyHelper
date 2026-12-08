"""Идемпотентное подтверждение пачки расходов."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261203_0018"
down_revision = "20261130_0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "expense_batch_requests",
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("expense_ids", postgresql.ARRAY(postgresql.UUID(as_uuid=True)), nullable=True),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
    )


def downgrade() -> None:
    op.drop_table("expense_batch_requests")
