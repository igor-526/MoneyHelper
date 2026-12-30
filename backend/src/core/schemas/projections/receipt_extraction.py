from datetime import date
from typing import Annotated, Self
from uuid import UUID

from pydantic import ConfigDict, Field, PrivateAttr, model_validator
from pydantic_core import PydanticCustomError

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


class ModelReceipt(BaseSchema):
    """Чек, распознанный ИИ на фотографии."""

    currency: str = Field(pattern=r"^[A-Z]{3,8}$", description="Код валюты чека")
    occurred_at: date | None = Field(description="Дата покупки по чеку")
    total: Annotated[Money, Field(ge=0)] = Field(description="Итоговая сумма чека из ответа модели")
    positions: list[ExtractedPosition] = Field(max_length=500, description="Позиции чека")

    @model_validator(mode="after")
    def validate_vnd_amounts(self) -> Self:
        if self.currency == "VND":
            amounts = [self.total, *(position.amount for position in self.positions)]
            if any(amount != amount.to_integral_value() for amount in amounts):
                raise PydanticCustomError("vnd_amount", "Суммы в донгах должны быть целыми")
        return self


class ExtractedReceipt(ModelReceipt):
    """Проверенный чек для сохранения и расчёта предпросмотра."""

    total: PositiveMoney = Field(description="Итоговая сумма чека")
    positions: list[ExtractedPosition] = Field(min_length=1, max_length=500, description="Позиции чека")


class ModelReceiptCollection(BaseSchema):
    """Ответ модели до проверки наличия чека и цен."""

    receipts: list[ModelReceipt] = Field(description="Чеки из ответа модели")


class ModelPhotoExtraction(ModelReceiptCollection):
    """Ответ модели с чеками одной фотографии."""

    receipts: list[ModelReceipt] = Field(max_length=10, description="Чеки из ответа модели")


class ReceiptResponseMetadata(BaseSchema):
    """Безопасные метаданные конкретного ответа модели."""

    model_config = ConfigDict(frozen=True)

    finish_reason: str | None = Field(default=None, description="Категория завершения генерации")
    refusal: str | None = Field(default=None, description="Категория отказа модели")
    completion_tokens: int | None = Field(default=None, description="Число токенов ответа")


class ReceiptModelResponse(BaseSchema):
    """Результат модели с метаданными для диагностики в памяти."""

    _metadata: ReceiptResponseMetadata | None = PrivateAttr(default=None)

    @property
    def metadata(self) -> ReceiptResponseMetadata | None:
        return self._metadata

    def with_metadata(self, metadata: ReceiptResponseMetadata) -> Self:
        self._metadata = metadata
        return self


class ReceiptCollection(ReceiptModelResponse):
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


class ReceiptClassification(ReceiptModelResponse):
    """Классификация переданной порции позиций."""

    model_config = ConfigDict(extra="forbid")

    rows: list[ClassifiedReceiptRow] = Field(description="Результаты по исходным идентификаторам")


class QRRefinement(ReceiptModelResponse):
    """Исправления по позициям фискального чека."""

    model_config = ConfigDict(extra="forbid")

    rows: list[RefinedQRRow] = Field(description="Исправления по исходным идентификаторам")
