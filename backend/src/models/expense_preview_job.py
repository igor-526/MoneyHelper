from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

from utils.basemodel import metadata

from .types import MONEY

expense_preview_jobs = Table(
    "expense_preview_jobs",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("workspace_id", UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("user_id", UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("idempotency_key", UUID(as_uuid=True), nullable=False),
    Column("fingerprint", String(64), nullable=False),
    Column("status", String(10), nullable=False),
    Column("error_code", String(16)),
    Column("job_type", String(5), nullable=False, server_default="photo"),
    Column("queued_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("started_at", DateTime(timezone=True)),
    Column("wallet_id", UUID(as_uuid=True)),
    Column("wallet_amount", MONEY),
    Column("comment", String(1000)),
    Column("refine_comment", String(1000)),
    Column("refine_requested_at", DateTime(timezone=True)),
    Column("refine_error_code", String(16)),
    Column("confirmed_at", DateTime(timezone=True)),
    Column("confirmation_key", UUID(as_uuid=True)),
    Column("confirmation_fingerprint", String(64)),
    Column("confirmed_expense_ids", ARRAY(UUID(as_uuid=True))),
    Column("result", JSONB),
    UniqueConstraint("workspace_id", "idempotency_key", name="uq_expense_preview_jobs_workspace_key"),
    CheckConstraint("job_type IN ('photo', 'qr')", name="expense_preview_job_type"),
    CheckConstraint("status IN ('queued', 'running', 'succeeded', 'failed')", name="expense_preview_job_status"),
    Index("ix_expense_preview_jobs_workspace_created", "workspace_id", "created_at", "id"),
)

expense_preview_job_inputs = Table(
    "expense_preview_job_inputs",
    metadata,
    Column("job_id", UUID(as_uuid=True), ForeignKey("expense_preview_jobs.id", ondelete="CASCADE"), primary_key=True),
    Column("snapshot", JSONB, nullable=False),
    Column("extracted", JSONB),
)

expense_preview_job_files = Table(
    "expense_preview_job_files",
    metadata,
    Column("job_id", UUID(as_uuid=True), ForeignKey("expense_preview_jobs.id", ondelete="CASCADE"), nullable=False),
    Column("file_id", UUID(as_uuid=True), ForeignKey("files.id", ondelete="RESTRICT"), nullable=False),
    Column("position", Integer, nullable=False),
    PrimaryKeyConstraint("job_id", "file_id", name="pk_expense_preview_job_files"),
    UniqueConstraint("job_id", "position", name="uq_expense_preview_job_files_position"),
    CheckConstraint("position >= 0", name="ck_expense_preview_job_files_position_non_negative"),
    Index("ix_expense_preview_job_files_file_id", "file_id"),
)

expense_preview_outbox = Table(
    "expense_preview_outbox",
    metadata,
    Column("job_id", UUID(as_uuid=True), ForeignKey("expense_preview_jobs.id", ondelete="CASCADE"), primary_key=True),
    Column("next_attempt_at", DateTime(timezone=True), nullable=False),
    Column("claim_token", UUID(as_uuid=True)),
    Index("ix_expense_preview_outbox_attempt", "next_attempt_at"),
)

expense_preview_job_failures = Table(
    "expense_preview_job_failures",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column(
        "job_id",
        UUID(as_uuid=True),
        ForeignKey("expense_preview_jobs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    ),
    Column("metadata", JSONB, nullable=False, key="payload"),
    Column("raw_response", Text, nullable=False, server_default=""),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_expense_preview_job_failures_created_at", "created_at"),
)
