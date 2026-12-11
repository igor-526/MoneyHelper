from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, PlainSerializer, field_validator

from api.schemas.local_datetime import validate_local_datetime
from api.schemas.operation_filter import OperationIds
from api.schemas.tag_filter import TagList
from core.entities import CategoryType
from core.schemas import Money


class AnalyticsQueryParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_currency: UUID | None = None
    include_excluded: bool = False
    date_from: datetime | None = None
    date_to: datetime | None = None
    group_by: Literal["wallet", "category", "currency", "day"]
    wallet_id: UUID | None = None
    category_id: UUID | None = None
    wallet_ids: OperationIds | None = None
    category_ids: OperationIds | None = None
    currency_id: UUID | None = None
    type: CategoryType | None = None
    tags: TagList | None = None
    untagged: bool = False

    @field_validator("date_from", "date_to")
    @classmethod
    def ensure_local_range(cls, value: datetime | None) -> datetime | None:
        return validate_local_datetime(value)


class AnalyticsBucketOut(BaseModel):
    group_key: UUID | date
    income: Money
    expense: Money


class AnalyticsOut(BaseModel):
    display_currency_id: UUID
    buckets: list[AnalyticsBucketOut]
    unconverted_currencies: list[UUID]


class ExchangeRateHistoryQueryParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency_id: UUID
    quote_currency_id: UUID | None = None
    wallet_id: UUID | None = None
    include_excluded: bool = False
    date_from: datetime | None = None
    date_to: datetime | None = None
    tags: TagList | None = None
    untagged: bool = False

    @field_validator("date_from", "date_to")
    @classmethod
    def ensure_local_range(cls, value: datetime | None) -> datetime | None:
        return validate_local_datetime(value)


class ExchangeRatePointOut(BaseModel):
    date: date
    rate: Annotated[Decimal, PlainSerializer(lambda value: format(value, "f"), return_type=str)]


class ExchangeRateHistoryOut(BaseModel):
    base_currency_id: UUID
    quote_currency_id: UUID
    points: list[ExchangeRatePointOut]
    wallet_points: dict[UUID, list[ExchangeRatePointOut]]
