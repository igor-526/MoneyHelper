from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    PrimaryKeyConstraint,
    String,
    Table,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID

from models.types import MONEY
from utils.basemodel import metadata

transactions = Table(
    "transactions",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("workspace_id", UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
    Column("wallet_id", UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False),
    Column("category_id", UUID(as_uuid=True), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=True),
    Column("occurred_at", DateTime(timezone=False), nullable=False),
    Column("exclude_from_analytics", Boolean, nullable=False, server_default=false()),
    Column("is_rate_only", Boolean, nullable=False, server_default=false()),
    Column("comment", String(1000), nullable=True),
    Column("tags", ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")),
    Column(
        "linked_expense_id",
        UUID(as_uuid=True),
        ForeignKey("transactions.id", name="fk_transactions_linked_expense", ondelete="CASCADE"),
        nullable=True,
    ),
    UniqueConstraint("linked_expense_id", name="uq_transactions_linked_expense"),
    CheckConstraint("linked_expense_id <> id", name="ck_transactions_linked_expense_not_self"),
    CheckConstraint(
        "(is_rate_only AND workspace_id IS NULL AND category_id IS NULL AND linked_expense_id IS NULL) "
        "OR (NOT is_rate_only AND workspace_id IS NOT NULL AND category_id IS NOT NULL)",
        name="ck_transactions_rate_only_scope",
    ),
    CheckConstraint("NOT is_rate_only OR cardinality(tags) = 0", name="ck_transactions_rate_only_no_tags"),
    Index("ix_transactions_tags", "tags", postgresql_using="gin"),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=True),
)

transaction_legs = Table(
    "transaction_legs",
    metadata,
    Column("transaction_id", UUID(as_uuid=True), ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False),
    Column("currency_id", UUID(as_uuid=True), ForeignKey("currencies.id", ondelete="RESTRICT"), nullable=False),
    Column("amount", MONEY, nullable=False),
    PrimaryKeyConstraint("transaction_id", "currency_id"),
    CheckConstraint("amount > 0", name="ck_transaction_legs_amount_positive"),
)
