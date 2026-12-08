"""Фоновые задания предпросмотра расходов."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

revision = "20261204_0019"
down_revision = "20261203_0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "expense_preview_jobs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id", UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("idempotency_key", UUID(as_uuid=True), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("error_code", sa.String(16)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("result", JSONB),
        sa.UniqueConstraint("workspace_id", "idempotency_key", name="uq_expense_preview_jobs_workspace_key"),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')", name="expense_preview_job_status"
        ),
    )
    op.create_index("ix_expense_preview_jobs_expiry", "expense_preview_jobs", ["expires_at"])
    op.create_table(
        "expense_preview_job_inputs",
        sa.Column(
            "job_id",
            UUID(as_uuid=True),
            sa.ForeignKey("expense_preview_jobs.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("snapshot", JSONB, nullable=False),
        sa.Column("images", ARRAY(sa.LargeBinary), nullable=False),
        sa.Column("media_types", ARRAY(sa.String), nullable=False),
    )
    op.create_table(
        "expense_preview_outbox",
        sa.Column(
            "job_id",
            UUID(as_uuid=True),
            sa.ForeignKey("expense_preview_jobs.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("claim_token", UUID(as_uuid=True)),
    )
    op.create_index("ix_expense_preview_outbox_attempt", "expense_preview_outbox", ["next_attempt_at"])


def downgrade() -> None:
    op.drop_table("expense_preview_outbox")
    op.drop_table("expense_preview_job_inputs")
    op.drop_table("expense_preview_jobs")
