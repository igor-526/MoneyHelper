from datetime import datetime
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator

from ..baseschema import BaseSchema, Rate
from .fields import validate_local_datetime
from .pagination import PageParams


class FixedRateWrite(BaseSchema):
    """Данные для создания или изменения фиксированного курса."""

    model_config = ConfigDict(extra="forbid")

    wallet_id: UUID = Field(description="Идентификатор кошелька, к валюте которого относится курс")
    target_currency_id: UUID = Field(description="Идентификатор целевой валюты")
    rate: Rate = Field(gt=0, description="Единиц целевой валюты за единицу валюты кошелька, строка-десятичное")
    occurred_at: datetime = Field(description="Локальные дата и время фиксации курса без часового пояса")

    @field_validator("occurred_at", mode="before")
    @classmethod
    def require_local_date_and_time(cls, value: object) -> object:
        if not isinstance(value, datetime) and (
            not isinstance(value, str) or len(value) <= 10 or value[10] not in ("T", "t", " ")
        ):
            raise ValueError("Укажите дату и время")
        return value

    @field_validator("occurred_at")
    @classmethod
    def ensure_local_occurred_at(cls, value: datetime) -> datetime:
        validate_local_datetime(value)
        return value


class FixedRateOut(BaseSchema):
    """Фиксированный курс валюты кошелька к целевой валюте."""

    id: UUID = Field(description="Идентификатор фиксированного курса")
    wallet_id: UUID = Field(description="Идентификатор кошелька, к валюте которого относится курс")
    target_currency_id: UUID = Field(description="Идентификатор целевой валюты")
    rate: Rate = Field(description="Единиц целевой валюты за единицу валюты кошелька, строка-десятичное")
    occurred_at: datetime = Field(description="Локальные дата и время фиксации курса без часового пояса")


class FixedRateListParams(PageParams):
    """`PageParams` с фильтрами списка фиксированных курсов."""

    model_config = ConfigDict(extra="forbid")

    wallet_id: UUID | None = Field(default=None, description="Только курсы этого кошелька")
    source_currency_id: UUID | None = Field(default=None, description="Только курсы кошельков в этой валюте")
    target_currency_id: UUID | None = Field(default=None, description="Только курсы к этой целевой валюте")
    date_from: datetime | None = Field(
        default=None, description="Начало периода включительно: локальные дата и время без часового пояса"
    )
    date_to: datetime | None = Field(
        default=None, description="Конец периода включительно: локальные дата и время без часового пояса"
    )

    @field_validator("date_from", "date_to")
    @classmethod
    def ensure_local_range(cls, value: datetime | None) -> datetime | None:
        return validate_local_datetime(value)
