from sqlalchemy import Column, Computed, ForeignKey, ForeignKeyConstraint, Index, String, Table
from sqlalchemy.dialects.postgresql import UUID

from utils.basemodel import metadata

workspace_wallets = Table(
    "workspace_wallets",
    metadata,
    Column("workspace_id", UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True),
    Column("wallet_id", UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), primary_key=True),
    Column("auto_topup_category_id", UUID(as_uuid=True), nullable=True),
    Column("auto_topup_category_type", String(10), Computed("'income'", persisted=True), nullable=False),
    ForeignKeyConstraint(
        ["workspace_id", "auto_topup_category_id", "auto_topup_category_type"],
        ["categories.workspace_id", "categories.id", "categories.type"],
        name="fk_workspace_wallets_auto_topup_category_scope",
    ),
    Index("ix_workspace_wallets_auto_topup_category", "workspace_id", "auto_topup_category_id"),
    Index("ix_workspace_wallets_wallet", "wallet_id"),
)
