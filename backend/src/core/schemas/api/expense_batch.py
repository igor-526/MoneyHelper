from datetime import datetime
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator

from ..baseschema import BaseSchema, PositiveMoney
from .fields import COMMENT_MAX_LENGTH, normalize_comment_text, validate_local_datetime


class ExpenseBatchItem(BaseSchema):
    """Один расход в пакетном создании."""

    category_id: UUID = Field(description="Идентификатор категории расхода")
    amount: PositiveMoney = Field(description="Сумма расхода в валюте кошелька, строка-десятичное")
    auto_topup_amount: PositiveMoney | None = Field(
        default=None,
        description="Сумма автопополнения в валюте воркспейса, строка-десятичное; без значения — без автопополнения",
    )
    comment: str | None = Field(default=None, max_length=COMMENT_MAX_LENGTH, description="Комментарий к расходу")


class ExpenseBatchCreate(BaseSchema):
    """Пакет расходов из одного кошелька на один момент времени."""

    wallet_id: UUID = Field(description="Идентификатор кошелька списания")
    occurred_at: datetime = Field(description="Локальные дата и время операций без часового пояса")
    items: list[ExpenseBatchItem] = Field(min_length=1, description="Создаваемые расходы, хотя бы один")


class ExpenseBatchItemInput(ExpenseBatchItem):
    """Один расход в запросе пакетного создания с нормализацией комментария."""

    model_config = ConfigDict(extra="forbid")

    @field_validator("comment")
    @classmethod
    def normalize_comment(cls, value: str | None) -> str | None:
        return normalize_comment_text(value)


class ExpenseBatchCreateInput(ExpenseBatchCreate):
    """Запрос на пакетное создание расходов."""

    model_config = ConfigDict(extra="forbid")

    items: list[ExpenseBatchItem] = Field(min_length=1, description="Создаваемые расходы, хотя бы один")

    @field_validator("occurred_at")
    @classmethod
    def ensure_local_occurred_at(cls, value: datetime) -> datetime:
        validate_local_datetime(value)
        return value

    @field_validator("items", mode="before")
    @classmethod
    def parse_items(cls, value: object) -> object:
        if isinstance(value, list):
            return [ExpenseBatchItemInput.model_validate(item) for item in value]
        return value


class ExpenseBatchCreated(BaseSchema):
    """Результат пакетного создания расходов."""

    ids: list[UUID] = Field(description="Идентификаторы созданных расходов в порядке позиций запроса")
