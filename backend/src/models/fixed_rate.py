from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, Numeric, Table
from sqlalchemy.dialects.postgresql import UUID

from core.schemas.rate import RATE_DECIMAL_PLACES, RATE_MAX_DIGITS
from utils.basemodel import metadata

fixed_rates = Table(
    "fixed_rates",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("wallet_id", UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False),
    Column("target_currency_id", UUID(as_uuid=True), ForeignKey("currencies.id", ondelete="RESTRICT"), nullable=False),
    Column("rate", Numeric(RATE_MAX_DIGITS, RATE_DECIMAL_PLACES), nullable=False),
    Column("occurred_at", DateTime(timezone=False), nullable=False),
    CheckConstraint("rate > 0 AND rate <> 'NaN'::numeric", name="ck_fixed_rates_positive_rate"),
)

Index(
    "ix_fixed_rates_wallet_target_latest",
    fixed_rates.c.wallet_id,
    fixed_rates.c.target_currency_id,
    fixed_rates.c.occurred_at.desc(),
    fixed_rates.c.id.desc(),
)
