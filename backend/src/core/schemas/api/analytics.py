from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import ConfigDict, Field, PlainSerializer, field_validator

from core.entities import CategoryType

from ..baseschema import BaseSchema, Money
from .fields import OperationIds, TagList, validate_local_datetime


class AnalyticsQueryParams(BaseSchema):
    """Параметры запроса сводки доходов и расходов с группировкой."""

    model_config = ConfigDict(extra="forbid")

    display_currency: UUID | None = Field(
        default=None,
        description="Валюта отображения: валюта воркспейса или его кошелька; по умолчанию валюта воркспейса",
    )
    include_excluded: bool = Field(default=False, description="Учитывать операции, исключённые из аналитики")
    date_from: datetime | None = Field(
        default=None, description="Начало периода включительно: локальные дата и время без часового пояса"
    )
    date_to: datetime | None = Field(
        default=None, description="Конец периода включительно: локальные дата и время без часового пояса"
    )
    group_by: Literal["wallet", "category", "currency", "day"] = Field(
        description="Срез группировки: по кошельку, категории, валюте или дню"
    )
    wallet_id: UUID | None = Field(default=None, description="Только операции этого кошелька")
    category_id: UUID | None = Field(default=None, description="Только операции этой категории")
    wallet_ids: OperationIds | None = Field(
        default=None, description="Только операции этих кошельков; идентификаторы через запятую"
    )
    category_ids: OperationIds | None = Field(
        default=None, description="Только операции этих категорий; идентификаторы через запятую"
    )
    currency_id: UUID | None = Field(default=None, description="Только суммы в этой валюте")
    type: CategoryType | None = Field(default=None, description="Только доходы или только расходы")
    tags: TagList | None = Field(
        default=None, description="Только операции хотя бы с одним из тегов; теги через запятую"
    )
    untagged: bool = Field(default=False, description="Включить операции без тегов")

    @field_validator("date_from", "date_to")
    @classmethod
    def ensure_local_range(cls, value: datetime | None) -> datetime | None:
        return validate_local_datetime(value)


class AnalyticsBucketOut(BaseSchema):
    """Доходы и расходы одной группы сводки."""

    group_key: UUID | date = Field(
        description="Ключ группы: идентификатор кошелька, категории или валюты либо дата для группировки по дню"
    )
    income: Money = Field(description="Сумма доходов в валюте отображения, строка-десятичное")
    expense: Money = Field(description="Сумма расходов в валюте отображения, строка-десятичное")


class AnalyticsOut(BaseSchema):
    """Сводка доходов и расходов в валюте отображения."""

    display_currency_id: UUID = Field(description="Идентификатор валюты отображения сумм")
    buckets: list[AnalyticsBucketOut] = Field(description="Группы сводки")
    unconverted_currencies: list[UUID] = Field(
        description="Валюты, суммы в которых не удалось пересчитать в валюту отображения и которые не вошли в сводку"
    )


class ExchangeRateHistoryQueryParams(BaseSchema):
    """Параметры запроса истории курса валюты к валюте воркспейса."""

    model_config = ConfigDict(extra="forbid")

    currency_id: UUID = Field(description="Идентификатор базовой валюты, курс которой нужен")
    quote_currency_id: UUID | None = Field(
        default=None, description="Валюта котировки; допустима только валюта воркспейса, она же по умолчанию"
    )
    wallet_id: UUID | None = Field(default=None, description="Учитывать только операции этого кошелька")
    include_excluded: bool = Field(default=False, description="Учитывать операции, исключённые из аналитики")
    date_from: datetime | None = Field(
        default=None, description="Начало периода включительно: локальные дата и время без часового пояса"
    )
    date_to: datetime | None = Field(
        default=None, description="Конец периода включительно: локальные дата и время без часового пояса"
    )
    tags: TagList | None = Field(
        default=None, description="Только операции хотя бы с одним из тегов; теги через запятую"
    )
    untagged: bool = Field(default=False, description="Включить операции без тегов")

    @field_validator("date_from", "date_to")
    @classmethod
    def ensure_local_range(cls, value: datetime | None) -> datetime | None:
        return validate_local_datetime(value)


class ExchangeRatePointOut(BaseSchema):
    """Курс за один день."""

    date: Annotated[date, Field(description="Дата точки")]
    rate: Annotated[Decimal, PlainSerializer(lambda value: format(value, "f"), return_type=str)] = Field(
        description="Средний за день курс: единиц валюты котировки за единицу базовой валюты, строка-десятичное"
    )


class ExchangeRateHistoryOut(BaseSchema):
    """История курса базовой валюты к валюте воркспейса по дням."""

    base_currency_id: UUID = Field(description="Идентификатор базовой валюты")
    quote_currency_id: UUID = Field(description="Идентификатор валюты котировки — валюты воркспейса")
    points: list[ExchangeRatePointOut] = Field(description="Курс по всем учтённым кошелькам, по дням")
    wallet_points: dict[UUID, list[ExchangeRatePointOut]] = Field(
        description="Курс по дням отдельно для каждого кошелька, ключ — идентификатор кошелька"
    )
