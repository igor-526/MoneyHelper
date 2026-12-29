from sqlalchemy import CheckConstraint, Column, ForeignKey, Numeric, String, Table
from sqlalchemy.dialects.postgresql import ARRAY, UUID

from utils.basemodel import metadata

expense_position_units = Table(
    "expense_position_units",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("code", String(32), nullable=False, unique=True),
    Column("label", String(100), nullable=False),
    Column("aliases", ARRAY(String), nullable=False),
    Column("base_code", String(32), ForeignKey("expense_position_units.code"), nullable=False),
    Column("factor", Numeric(), nullable=False),
    CheckConstraint("factor > 0 AND factor < 'Infinity'::numeric", name="expense_position_units_positive_factor"),
)
