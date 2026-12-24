import sqlalchemy as sa
from alembic import op

revision = "20261224_0025"
down_revision = "20261221_0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("categories", sa.Column("ai_description", sa.String(500), nullable=True))
    op.add_column("expense_preview_jobs", sa.Column("comment", sa.String(1000), nullable=True))
    op.add_column("expense_preview_jobs", sa.Column("refine_comment", sa.String(1000), nullable=True))
    op.add_column("expense_preview_jobs", sa.Column("refine_requested_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("expense_preview_jobs", sa.Column("refine_error_code", sa.String(16), nullable=True))


def downgrade() -> None:
    op.drop_column("expense_preview_jobs", "refine_error_code")
    op.drop_column("expense_preview_jobs", "refine_requested_at")
    op.drop_column("expense_preview_jobs", "refine_comment")
    op.drop_column("expense_preview_jobs", "comment")
    op.drop_column("categories", "ai_description")
