from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from core.entities.base import Entity


class FixedRate(Entity):
    wallet_id: UUID
    target_currency_id: UUID
    rate: Decimal
    occurred_at: datetime


@dataclass(frozen=True)
class FixedRateObservation:
    id: UUID
    wallet_id: UUID
    rate: Decimal
    occurred_at: datetime
