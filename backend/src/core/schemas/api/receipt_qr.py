from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, StrictStr, field_validator
from pydantic.json_schema import SkipJsonSchema

from ..baseschema import BaseSchema


class ReceiptQRInput(BaseSchema):
    """Строка российского фискального QR."""

    model_config = ConfigDict(extra="forbid")
    qrraw: StrictStr = Field(description="Исходная строка QR")


class ReceiptQRPreviewInput(ReceiptQRInput):
    """Параметры импорта российского чека."""

    wallet_id: UUID = Field(description="Кошелёк списания")
    category_ids: list[UUID] = Field(default_factory=list, description="Допустимые категории расходов")
    wallet_amount: StrictStr | SkipJsonSchema[None] = Field(
        default_factory=lambda: None, description="Сумма списания для валютного кошелька"
    )
    comment: StrictStr | SkipJsonSchema[None] = Field(
        default_factory=lambda: None, max_length=1000, description="Комментарий пользователя"
    )

    @field_validator("wallet_amount")
    @classmethod
    def require_amount_string(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("Сумма списания должна быть строкой")
        return value

    @field_validator("comment", mode="before")
    @classmethod
    def trim_comment(cls, value: object) -> object:
        if value is None:
            raise ValueError("Комментарий должен быть строкой")
        return value.strip() or None if isinstance(value, str) else value


class ReceiptQRValidated(BaseSchema):
    """Проверенные параметры российского фискального QR."""

    receipt_at: datetime = Field(description="Местное время чека")
    receipt_total: str = Field(description="Итог чека в рублях")
    currency: Literal["RUB"] = Field(description="Валюта чека")
    fn: str = Field(description="Номер фискального накопителя")
    i: str = Field(description="Номер фискального документа")
    fp: str = Field(description="Фискальный признак документа")
    n: Literal[1] = Field(description="Признак расчёта «приход»")


class ReceiptQRCapability(BaseSchema):
    """Доступность источников импорта чеков."""

    enabled: bool = Field(description="Доступность импорта по фото")
    qr_enabled: bool = Field(description="Доступность импорта по QR")
