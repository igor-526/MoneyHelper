"""Ручные курсы валютных кошельков."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261130_0017"
down_revision = "20261126_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "fixed_rates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("wallet_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_currency_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rate", sa.Numeric(28, 10), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=False), nullable=False),
        sa.ForeignKeyConstraint(["wallet_id"], ["wallets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_currency_id"], ["currencies.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("rate > 0 AND rate <> 'NaN'::numeric", name="ck_fixed_rates_positive_rate"),
    )
    op.create_index(
        "ix_fixed_rates_wallet_target_latest",
        "fixed_rates",
        ["wallet_id", "target_currency_id", sa.text("occurred_at DESC"), sa.text("id DESC")],
    )


def downgrade() -> None:
    op.drop_table("fixed_rates")
