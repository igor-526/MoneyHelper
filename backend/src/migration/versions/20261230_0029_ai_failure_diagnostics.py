"""Диагностика сбоев AI-распознавания."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "20261230_0029"
down_revision = "20261229_0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "expense_preview_job_failures",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "job_id",
            UUID(as_uuid=True),
            sa.ForeignKey("expense_preview_jobs.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("metadata", JSONB, nullable=False),
        sa.Column("raw_response", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_expense_preview_job_failures_created_at", "expense_preview_job_failures", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_expense_preview_job_failures_created_at", table_name="expense_preview_job_failures")
    op.drop_table("expense_preview_job_failures")
