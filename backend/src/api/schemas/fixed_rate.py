from datetime import datetime
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator

from api.schemas.local_datetime import validate_local_datetime
from core.schemas import PageParams, Rate
from core.schemas.base import Schema


class FixedRateWrite(Schema):
    model_config = ConfigDict(extra="forbid")

    wallet_id: UUID
    target_currency_id: UUID
    rate: Rate = Field(gt=0)
    occurred_at: datetime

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


class FixedRateOut(Schema):
    id: UUID
    wallet_id: UUID
    target_currency_id: UUID
    rate: Rate
    occurred_at: datetime


class FixedRateListParams(PageParams):
    model_config = ConfigDict(extra="forbid")

    wallet_id: UUID | None = None
    source_currency_id: UUID | None = None
    target_currency_id: UUID | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None

    @field_validator("date_from", "date_to")
    @classmethod
    def ensure_local_range(cls, value: datetime | None) -> datetime | None:
        return validate_local_datetime(value)
