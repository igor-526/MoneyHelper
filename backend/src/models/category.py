from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Table,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID

from utils.basemodel import metadata

categories = Table(
    "categories",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("workspace_id", UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("type", String(10), nullable=False),
    Column("name", String(100), nullable=False),
    Column("icon", String(50), nullable=False),
    Column("parent_id", UUID(as_uuid=True), nullable=True),
    Column("ai_description", String(500), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=True),
    CheckConstraint("type IN ('income', 'expense')", name="ck_categories_type_valid"),
    CheckConstraint("parent_id <> id", name="ck_categories_parent_not_self"),
    UniqueConstraint("workspace_id", "type", "name", name="uq_categories_workspace_id_type_name"),
    UniqueConstraint("workspace_id", "id", "type", name="uq_categories_workspace_id_id_type"),
    ForeignKeyConstraint(
        ["workspace_id", "parent_id", "type"],
        ["categories.workspace_id", "categories.id", "categories.type"],
        name="fk_categories_parent",
    ),
    Index("ix_categories_workspace_parent", "workspace_id", "parent_id"),
)
