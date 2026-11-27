from sqlalchemy import Column, Computed, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, Table
from sqlalchemy.dialects.postgresql import UUID

from utils.basemodel import metadata

wallets = Table(
    "wallets",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("workspace_id", UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("name", String(100), nullable=False),
    Column("icon", String(50), nullable=False),
    Column("currency_id", UUID(as_uuid=True), ForeignKey("currencies.id", ondelete="RESTRICT"), nullable=False),
    Column("auto_topup_category_id", UUID(as_uuid=True), nullable=True),
    Column("auto_topup_category_type", String(10), Computed("'income'", persisted=True), nullable=False),
    ForeignKeyConstraint(
        ["workspace_id", "auto_topup_category_id", "auto_topup_category_type"],
        ["categories.workspace_id", "categories.id", "categories.type"],
        name="fk_wallets_auto_topup_category_scope",
    ),
    Index("ix_wallets_auto_topup_category", "workspace_id", "auto_topup_category_id"),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=True),
)
