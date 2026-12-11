import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = "20261210_0023"
down_revision = "20261210_0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "transactions",
        sa.Column("tags", ARRAY(sa.Text()), nullable=False, server_default=sa.text("'{}'::text[]")),
    )
    op.create_check_constraint(
        "ck_transactions_rate_only_no_tags",
        "transactions",
        "NOT is_rate_only OR cardinality(tags) = 0",
    )
    op.create_index("ix_transactions_tags", "transactions", ["tags"], postgresql_using="gin")


def downgrade() -> None:
    op.drop_index("ix_transactions_tags", table_name="transactions")
    op.drop_constraint("ck_transactions_rate_only_no_tags", "transactions", type_="check")
    op.drop_column("transactions", "tags")
