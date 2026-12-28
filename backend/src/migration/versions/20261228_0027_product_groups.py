import sqlalchemy as sa
from alembic import op

revision = "20261228_0027"
down_revision = "20261228_0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "products",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_products_name"),
        sa.UniqueConstraint("workspace_id", "name", name="uq_products_workspace_name"),
    )
    op.create_table(
        "product_groups",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_product_groups_name"),
        sa.UniqueConstraint("workspace_id", "name", name="uq_product_groups_workspace_name"),
    )
    op.create_table(
        "product_group_groups",
        sa.Column("parent_id", sa.Uuid(), sa.ForeignKey("product_groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("child_id", sa.Uuid(), sa.ForeignKey("product_groups.id", ondelete="CASCADE"), nullable=False),
        sa.PrimaryKeyConstraint("parent_id", "child_id"),
        sa.CheckConstraint("parent_id <> child_id", name="ck_product_group_groups_not_self"),
    )
    op.create_index("ix_product_group_groups_child", "product_group_groups", ["child_id"])
    op.create_table(
        "product_group_products",
        sa.Column("group_id", sa.Uuid(), sa.ForeignKey("product_groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.PrimaryKeyConstraint("group_id", "product_id"),
    )
    op.create_index("ix_product_group_products_product", "product_group_products", ["product_id"])

    op.add_column("expense_positions", sa.Column("product_id", sa.Uuid(), nullable=True))
    op.execute(
        """
        INSERT INTO products (id, workspace_id, name, created_at)
        SELECT gen_random_uuid(), source.workspace_id, source.name, now()
        FROM (
            SELECT DISTINCT t.workspace_id, p.name
            FROM expense_positions p
            JOIN transactions t ON t.id = p.transaction_id
        ) AS source
        """
    )
    op.execute(
        """
        UPDATE expense_positions p
        SET product_id = pr.id
        FROM transactions t, products pr
        WHERE t.id = p.transaction_id AND pr.workspace_id = t.workspace_id AND pr.name = p.name
        """
    )
    op.alter_column("expense_positions", "product_id", nullable=False)
    op.create_foreign_key(
        "fk_expense_positions_product_id", "expense_positions", "products", ["product_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_index("ix_expense_positions_product_id", "expense_positions", ["product_id"])


def downgrade() -> None:
    op.drop_index("ix_expense_positions_product_id", table_name="expense_positions")
    op.drop_constraint("fk_expense_positions_product_id", "expense_positions", type_="foreignkey")
    op.drop_column("expense_positions", "product_id")
    op.drop_table("product_group_products")
    op.drop_table("product_group_groups")
    op.drop_table("product_groups")
    op.drop_table("products")
