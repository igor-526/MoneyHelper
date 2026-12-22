from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import ConfigDict, Field

from ..baseschema import BaseSchema


class FixedRateObservation(BaseSchema):
    """Наблюдение фиксированного курса для расчёта истории курсов."""

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(description="Идентификатор фиксированного курса")
    wallet_id: UUID = Field(description="Идентификатор кошелька")
    rate: Decimal = Field(description="Значение фиксированного курса")
    occurred_at: datetime = Field(description="Момент фиксации курса")


class FixedRateFilters(BaseSchema):
    """Фильтры выборки фиксированных курсов."""

    model_config = ConfigDict(frozen=True)

    wallet_id: UUID | None = Field(default=None, description="Идентификатор кошелька")
    source_currency_id: UUID | None = Field(default=None, description="Идентификатор исходной валюты")
    target_currency_id: UUID | None = Field(default=None, description="Идентификатор целевой валюты")
    date_from: datetime | None = Field(default=None, description="Начало периода включительно")
    date_to: datetime | None = Field(default=None, description="Конец периода включительно")
