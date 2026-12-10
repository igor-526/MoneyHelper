import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "20261209_0021"
down_revision = "20261207_0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("wallets", sa.Column("user_id", UUID(as_uuid=True), nullable=True))
    op.add_column("wallets", sa.Column("base_currency_id", UUID(as_uuid=True), nullable=True))
    op.execute(
        "UPDATE wallets SET user_id = workspaces.user_id, base_currency_id = workspaces.currency_id "
        "FROM workspaces WHERE wallets.workspace_id = workspaces.id"
    )
    op.alter_column("wallets", "user_id", nullable=False)
    op.alter_column("wallets", "base_currency_id", nullable=False)
    op.create_foreign_key("wallets_user_id_fkey", "wallets", "users", ["user_id"], ["id"], ondelete="CASCADE")
    op.create_foreign_key(
        "wallets_base_currency_id_fkey", "wallets", "currencies", ["base_currency_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_table(
        "workspace_wallets",
        sa.Column(
            "workspace_id", UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("wallet_id", UUID(as_uuid=True), sa.ForeignKey("wallets.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("auto_topup_category_id", UUID(as_uuid=True), nullable=True),
        sa.Column("auto_topup_category_type", sa.String(10), sa.Computed("'income'", persisted=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["workspace_id", "auto_topup_category_id", "auto_topup_category_type"],
            ["categories.workspace_id", "categories.id", "categories.type"],
            name="fk_workspace_wallets_auto_topup_category_scope",
        ),
    )
    op.create_index(
        "ix_workspace_wallets_auto_topup_category", "workspace_wallets", ["workspace_id", "auto_topup_category_id"]
    )
    op.create_index("ix_workspace_wallets_wallet", "workspace_wallets", ["wallet_id"])
    op.execute(
        "INSERT INTO workspace_wallets (workspace_id, wallet_id, auto_topup_category_id) "
        "SELECT workspace_id, id, auto_topup_category_id FROM wallets"
    )
    op.drop_constraint("fk_wallets_auto_topup_category_scope", "wallets", type_="foreignkey")
    op.drop_index("ix_wallets_auto_topup_category", table_name="wallets")
    op.drop_column("wallets", "auto_topup_category_type")
    op.drop_column("wallets", "auto_topup_category_id")
    op.drop_column("wallets", "workspace_id")
    op.add_column("transactions", sa.Column("is_rate_only", sa.Boolean, nullable=False, server_default=sa.false()))
    op.alter_column("transactions", "workspace_id", nullable=True)
    op.alter_column("transactions", "category_id", nullable=True)
    op.create_check_constraint(
        "ck_transactions_rate_only_scope",
        "transactions",
        "(is_rate_only AND workspace_id IS NULL AND category_id IS NULL AND linked_expense_id IS NULL) "
        "OR (NOT is_rate_only AND workspace_id IS NOT NULL AND category_id IS NOT NULL)",
    )
    op.drop_constraint("transactions_wallet_id_fkey", "transactions", type_="foreignkey")
    op.create_foreign_key(
        "transactions_wallet_id_fkey", "transactions", "wallets", ["wallet_id"], ["id"], ondelete="CASCADE"
    )


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN "
        "IF EXISTS (SELECT 1 FROM transactions WHERE is_rate_only) "
        "OR EXISTS (SELECT wallets.id FROM wallets LEFT JOIN workspace_wallets "
        "ON workspace_wallets.wallet_id = wallets.id GROUP BY wallets.id "
        "HAVING count(workspace_wallets.wallet_id) <> 1) "
        "THEN RAISE EXCEPTION 'Откат невозможен без потери общих данных кошельков'; "
        "END IF; END $$"
    )
    op.drop_constraint("transactions_wallet_id_fkey", "transactions", type_="foreignkey")
    op.create_foreign_key(
        "transactions_wallet_id_fkey", "transactions", "wallets", ["wallet_id"], ["id"], ondelete="RESTRICT"
    )
    op.drop_constraint("ck_transactions_rate_only_scope", "transactions", type_="check")
    op.alter_column("transactions", "category_id", nullable=False)
    op.alter_column("transactions", "workspace_id", nullable=False)
    op.drop_column("transactions", "is_rate_only")
    op.add_column("wallets", sa.Column("workspace_id", UUID(as_uuid=True), nullable=True))
    op.add_column("wallets", sa.Column("auto_topup_category_id", UUID(as_uuid=True), nullable=True))
    op.add_column(
        "wallets",
        sa.Column("auto_topup_category_type", sa.String(10), sa.Computed("'income'", persisted=True), nullable=False),
    )
    op.execute(
        "UPDATE wallets SET workspace_id = workspace_wallets.workspace_id, "
        "auto_topup_category_id = workspace_wallets.auto_topup_category_id FROM workspace_wallets "
        "WHERE wallets.id = workspace_wallets.wallet_id"
    )
    op.alter_column("wallets", "workspace_id", nullable=False)
    op.create_foreign_key(
        "wallets_workspace_id_fkey", "wallets", "workspaces", ["workspace_id"], ["id"], ondelete="CASCADE"
    )
    op.create_foreign_key(
        "fk_wallets_auto_topup_category_scope",
        "wallets",
        "categories",
        ["workspace_id", "auto_topup_category_id", "auto_topup_category_type"],
        ["workspace_id", "id", "type"],
    )
    op.create_index("ix_wallets_auto_topup_category", "wallets", ["workspace_id", "auto_topup_category_id"])
    op.drop_table("workspace_wallets")
    op.drop_column("wallets", "base_currency_id")
    op.drop_column("wallets", "user_id")
