"""Хранение заданий до подтверждения и удаление по запросу."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, UUID

revision = "20261207_0020"
down_revision = "20261204_0019"
branch_labels = None
depends_on = None

TABLE = "expense_preview_jobs"


def upgrade() -> None:
    op.drop_index("ix_expense_preview_jobs_expiry", table_name=TABLE)
    op.drop_column(TABLE, "expires_at")
    op.add_column(TABLE, sa.Column("wallet_id", UUID(as_uuid=True)))
    op.add_column(TABLE, sa.Column("wallet_amount", sa.Numeric(24, 8)))
    op.add_column(TABLE, sa.Column("confirmed_at", sa.DateTime(timezone=True)))
    op.add_column(TABLE, sa.Column("confirmation_key", UUID(as_uuid=True)))
    op.add_column(TABLE, sa.Column("confirmation_fingerprint", sa.String(64)))
    op.add_column(TABLE, sa.Column("confirmed_expense_ids", ARRAY(UUID(as_uuid=True))))
    op.create_index("ix_expense_preview_jobs_workspace_created", TABLE, ["workspace_id", "created_at", "id"])


def downgrade() -> None:
    op.drop_index("ix_expense_preview_jobs_workspace_created", table_name=TABLE)
    op.drop_column(TABLE, "confirmed_expense_ids")
    op.drop_column(TABLE, "confirmation_fingerprint")
    op.drop_column(TABLE, "confirmation_key")
    op.drop_column(TABLE, "confirmed_at")
    op.drop_column(TABLE, "wallet_amount")
    op.drop_column(TABLE, "wallet_id")
    op.add_column(
        TABLE,
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.alter_column(TABLE, "expires_at", server_default=None)
    op.create_index("ix_expense_preview_jobs_expiry", TABLE, ["expires_at"])
