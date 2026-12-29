from datetime import date
from typing import Annotated
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from core.entities import EXPENSE_POSITION_NAME_LENGTH, EXPENSE_POSITION_UNIT_LENGTH

from ..baseschema import BaseSchema, Money, PositiveMoney


class ExtractedPosition(BaseSchema):
    """Позиция чека, распознанная ИИ."""

    row_id: str | None = Field(default=None, description="Устойчивый идентификатор строки")
    fiscal_quantity: PositiveMoney | None = Field(default=None, description="Количество из фискального документа")
    fiscal_unit: str | None = Field(default=None, description="Единица измерения фискальной позиции")
    name: str = Field(min_length=1, max_length=EXPENSE_POSITION_NAME_LENGTH, description="Название товара или услуги")
    quantity: str = Field(
        min_length=1, max_length=EXPENSE_POSITION_UNIT_LENGTH, description="Количество в формате чека"
    )
    amount: Annotated[Money, Field(ge=0)] = Field(description="Стоимость позиции в валюте чека")
    category_id: UUID | None = Field(default=None, description="Идентификатор предложенной категории расходов")


class ExtractedReceipt(BaseSchema):
    """Чек, распознанный ИИ на фотографии."""

    currency: str = Field(pattern=r"^[A-Z]{3,8}$", description="Код валюты чека")
    occurred_at: date | None = Field(description="Дата покупки по чеку")
    total: PositiveMoney = Field(description="Итоговая сумма чека")
    positions: list[ExtractedPosition] = Field(min_length=1, max_length=500, description="Позиции чека")

    @model_validator(mode="after")
    def validate_vnd_amounts(self) -> ExtractedReceipt:
        if self.currency == "VND":
            amounts = [self.total, *(position.amount for position in self.positions)]
            if any(amount != amount.to_integral_value() for amount in amounts):
                raise ValueError("Суммы в донгах должны быть целыми")
        return self


class ReceiptCollection(BaseSchema):
    """Извлечённые чеки задания."""

    receipts: list[ExtractedReceipt] = Field(min_length=1, description="Распознанные чеки")


class PhotoExtraction(ReceiptCollection):
    """Результат распознавания чеков на одной фотографии."""

    receipts: list[ExtractedReceipt] = Field(min_length=1, max_length=10, description="Распознанные чеки")


class ClassifiedReceiptRow(BaseSchema):
    """Ответ классификации позиции по устойчивому идентификатору."""

    model_config = ConfigDict(extra="forbid")

    row_id: str = Field(description="Идентификатор исходной строки")
    category_id: UUID | None = Field(default=None, description="Предложенная категория")
    unit: str | None = Field(default=None, description="Предложенная единица")


class RefinedQRRow(ClassifiedReceiptRow):
    """Допустимые изменения одной позиции фискального чека."""

    quantity: PositiveMoney | None = Field(default=None, description="Исправленное количество")


class ReceiptClassification(BaseSchema):
    """Классификация переданной порции позиций."""

    model_config = ConfigDict(extra="forbid")

    rows: list[ClassifiedReceiptRow] = Field(description="Результаты по исходным идентификаторам")


class QRRefinement(BaseSchema):
    """Исправления по позициям фискального чека."""

    model_config = ConfigDict(extra="forbid")

    rows: list[RefinedQRRow] = Field(description="Исправления по исходным идентификаторам")
