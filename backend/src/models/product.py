from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    PrimaryKeyConstraint,
    String,
    Table,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID

from core.entities import EXPENSE_POSITION_NAME_LENGTH, PRODUCT_GROUP_NAME_LENGTH
from utils.basemodel import metadata

products = Table(
    "products",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("workspace_id", UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("name", String(EXPENSE_POSITION_NAME_LENGTH), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("btrim(name) <> ''", name="ck_products_name"),
    UniqueConstraint("workspace_id", "name", name="uq_products_workspace_name"),
)

product_groups = Table(
    "product_groups",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("workspace_id", UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("name", String(PRODUCT_GROUP_NAME_LENGTH), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("btrim(name) <> ''", name="ck_product_groups_name"),
    UniqueConstraint("workspace_id", "name", name="uq_product_groups_workspace_name"),
)

product_group_groups = Table(
    "product_group_groups",
    metadata,
    Column("parent_id", UUID(as_uuid=True), ForeignKey("product_groups.id", ondelete="CASCADE"), nullable=False),
    Column("child_id", UUID(as_uuid=True), ForeignKey("product_groups.id", ondelete="CASCADE"), nullable=False),
    PrimaryKeyConstraint("parent_id", "child_id"),
    CheckConstraint("parent_id <> child_id", name="ck_product_group_groups_not_self"),
    Index("ix_product_group_groups_child", "child_id"),
)

product_group_products = Table(
    "product_group_products",
    metadata,
    Column("group_id", UUID(as_uuid=True), ForeignKey("product_groups.id", ondelete="CASCADE"), nullable=False),
    Column("product_id", UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
    PrimaryKeyConstraint("group_id", "product_id"),
    Index("ix_product_group_products_product", "product_id"),
)
