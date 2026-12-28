from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, Integer, String, Table, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID

from core.entities import EXPENSE_POSITION_NAME_LENGTH, EXPENSE_POSITION_UNIT_LENGTH
from utils.basemodel import metadata

from .types import MONEY

expense_positions = Table(
    "expense_positions",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("transaction_id", UUID(as_uuid=True), ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False),
    Column("product_id", UUID(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
    Column("ordinal", Integer, nullable=False),
    Column("name", String(EXPENSE_POSITION_NAME_LENGTH), nullable=False),
    Column("quantity", MONEY, nullable=False),
    Column("unit", String(EXPENSE_POSITION_UNIT_LENGTH), nullable=True),
    Column("amount", MONEY, nullable=False),
    CheckConstraint("ordinal >= 0", name="ck_expense_positions_ordinal"),
    CheckConstraint("btrim(name) <> ''", name="ck_expense_positions_name"),
    CheckConstraint("quantity > 0", name="ck_expense_positions_quantity"),
    CheckConstraint("amount >= 0", name="ck_expense_positions_amount"),
    UniqueConstraint(
        "transaction_id",
        "ordinal",
        name="uq_expense_positions_transaction_ordinal",
        deferrable=True,
        initially="DEFERRED",
    ),
    Index("ix_expense_positions_product_id", "product_id"),
)
