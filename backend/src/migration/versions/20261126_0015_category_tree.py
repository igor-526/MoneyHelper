"""Родительские категории."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261126_0015"
down_revision = "20261103_0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("categories", sa.Column("parent_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_check_constraint("ck_categories_parent_not_self", "categories", "parent_id <> id")
    op.create_unique_constraint("uq_categories_workspace_id_id_type", "categories", ["workspace_id", "id", "type"])
    op.create_foreign_key(
        "fk_categories_parent",
        "categories",
        "categories",
        ["workspace_id", "parent_id", "type"],
        ["workspace_id", "id", "type"],
    )
    op.create_index("ix_categories_workspace_parent", "categories", ["workspace_id", "parent_id"])


def downgrade() -> None:
    op.drop_index("ix_categories_workspace_parent", table_name="categories")
    op.drop_constraint("fk_categories_parent", "categories", type_="foreignkey")
    op.drop_constraint("uq_categories_workspace_id_id_type", "categories", type_="unique")
    op.drop_constraint("ck_categories_parent_not_self", "categories", type_="check")
    op.drop_column("categories", "parent_id")
