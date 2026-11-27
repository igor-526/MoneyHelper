"""Категория автопополнения и связь с расходом."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261126_0016"
down_revision = "20261126_0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("wallets", sa.Column("auto_topup_category_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column(
        "wallets",
        sa.Column("auto_topup_category_type", sa.String(10), sa.Computed("'income'", persisted=True), nullable=False),
    )
    op.create_foreign_key(
        "fk_wallets_auto_topup_category_scope",
        "wallets",
        "categories",
        ["workspace_id", "auto_topup_category_id", "auto_topup_category_type"],
        ["workspace_id", "id", "type"],
    )
    op.create_index("ix_wallets_auto_topup_category", "wallets", ["workspace_id", "auto_topup_category_id"])
    op.add_column("transactions", sa.Column("linked_expense_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_transactions_linked_expense",
        "transactions",
        "transactions",
        ["linked_expense_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_unique_constraint("uq_transactions_linked_expense", "transactions", ["linked_expense_id"])
    op.create_check_constraint("ck_transactions_linked_expense_not_self", "transactions", "linked_expense_id <> id")


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM transactions WHERE linked_expense_id IS NOT NULL"))
    op.drop_column("transactions", "linked_expense_id")
    op.drop_index("ix_wallets_auto_topup_category", table_name="wallets")
    op.drop_column("wallets", "auto_topup_category_type")
    op.drop_column("wallets", "auto_topup_category_id")
