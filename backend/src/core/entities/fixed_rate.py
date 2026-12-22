from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import Field

from .base import Entity


class FixedRate(Entity):
    """Зафиксированный курс валюты кошелька к целевой валюте."""

    wallet_id: UUID = Field(description="Идентификатор кошелька")
    target_currency_id: UUID = Field(description="Идентификатор целевой валюты")
    rate: Decimal = Field(description="Фиксированный курс к целевой валюте")
    occurred_at: datetime = Field(description="Момент фиксации курса")
