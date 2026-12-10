import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, UUID

revision = "20261210_0022"
down_revision = "20261209_0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "files",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id", UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("stored_filename", sa.String(255), nullable=False),
        sa.Column("storage_key", sa.String(512), nullable=False),
        sa.Column("content_type", sa.String(128), nullable=False),
        sa.Column("size_bytes", sa.BigInteger, nullable=False),
        sa.Column("image_width", sa.Integer, nullable=True),
        sa.Column("image_height", sa.Integer, nullable=True),
        sa.Column("is_animated", sa.Boolean, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "stored_filename", name="uq_files_workspace_stored_filename"),
        sa.UniqueConstraint("storage_key", name="uq_files_storage_key"),
        sa.CheckConstraint("size_bytes > 0", name="ck_files_size_bytes_positive"),
        sa.CheckConstraint(
            "(image_width IS NULL AND image_height IS NULL) OR (image_width > 0 AND image_height > 0)",
            name="ck_files_image_dimensions",
        ),
    )
    op.create_index("ix_files_workspace_id", "files", ["workspace_id"])

    op.create_table(
        "transaction_files",
        sa.Column(
            "transaction_id", UUID(as_uuid=True), sa.ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("file_id", UUID(as_uuid=True), sa.ForeignKey("files.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("position", sa.Integer, nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("transaction_id", "file_id", name="pk_transaction_files"),
        sa.CheckConstraint("position >= 0", name="ck_transaction_files_position_non_negative"),
    )
    op.create_index("ix_transaction_files_file_id", "transaction_files", ["file_id"])

    op.create_table(
        "expense_preview_job_files",
        sa.Column(
            "job_id", UUID(as_uuid=True), sa.ForeignKey("expense_preview_jobs.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("file_id", UUID(as_uuid=True), sa.ForeignKey("files.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("job_id", "file_id", name="pk_expense_preview_job_files"),
        sa.UniqueConstraint("job_id", "position", name="uq_expense_preview_job_files_position"),
        sa.CheckConstraint("position >= 0", name="ck_expense_preview_job_files_position_non_negative"),
    )
    op.create_index("ix_expense_preview_job_files_file_id", "expense_preview_job_files", ["file_id"])

    op.drop_column("expense_preview_job_inputs", "images")
    op.drop_column("expense_preview_job_inputs", "media_types")


def downgrade() -> None:
    op.add_column(
        "expense_preview_job_inputs",
        sa.Column("images", ARRAY(sa.LargeBinary), nullable=False, server_default="{}"),
    )
    op.add_column(
        "expense_preview_job_inputs",
        sa.Column("media_types", ARRAY(sa.String), nullable=False, server_default="{}"),
    )
    op.alter_column("expense_preview_job_inputs", "images", server_default=None)
    op.alter_column("expense_preview_job_inputs", "media_types", server_default=None)

    op.drop_index("ix_expense_preview_job_files_file_id", table_name="expense_preview_job_files")
    op.drop_table("expense_preview_job_files")
    op.drop_index("ix_transaction_files_file_id", table_name="transaction_files")
    op.drop_table("transaction_files")
    op.drop_index("ix_files_workspace_id", table_name="files")
    op.drop_table("files")
