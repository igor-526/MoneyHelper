import sqlalchemy as sa
from alembic import op

revision = "20261228_0026"
down_revision = "20261224_0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "expense_positions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("transaction_id", sa.Uuid(), sa.ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("quantity", sa.Numeric(24, 8), nullable=False),
        sa.Column("unit", sa.String(40), nullable=True),
        sa.Column("amount", sa.Numeric(24, 8), nullable=False),
        sa.CheckConstraint("ordinal >= 0", name="ck_expense_positions_ordinal"),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_expense_positions_name"),
        sa.CheckConstraint("quantity > 0", name="ck_expense_positions_quantity"),
        sa.CheckConstraint("amount >= 0", name="ck_expense_positions_amount"),
        sa.UniqueConstraint(
            "transaction_id",
            "ordinal",
            name="uq_expense_positions_transaction_ordinal",
            deferrable=True,
            initially="DEFERRED",
        ),
    )


def downgrade() -> None:
    op.drop_table("expense_positions")
