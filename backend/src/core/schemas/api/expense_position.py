from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BeforeValidator, ConfigDict, Field, field_validator, model_validator

from core.entities import (
    EXPENSE_POSITION_NAME_LENGTH,
    EXPENSE_POSITION_UNIT_LENGTH,
    normalize_expense_position_unit,
)

from ..baseschema import BaseSchema, Money, PositiveMoney

_PositionAmount = Annotated[Money, Field(ge=0)]
_LegacyUnit = Annotated[str, Field(max_length=EXPENSE_POSITION_UNIT_LENGTH)]


def _parse_unit(value: object) -> object:
    if isinstance(value, str):
        if not value.strip():
            return None
        unit = normalize_expense_position_unit(value)
        if unit is None:
            raise ValueError("Выберите единицу измерения из каталога")
        return unit
    return value


_CatalogUnit = Annotated[str | None, BeforeValidator(_parse_unit)]


class _ExpensePositionFields(BaseSchema):
    """Общие реквизиты позиции в запросе."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=EXPENSE_POSITION_NAME_LENGTH, description="Наименование")
    quantity: PositiveMoney = Field(description="Положительное количество, строка-десятичное")
    unit: str | None = Field(default=None, description="Единица измерения")
    amount: _PositionAmount = Field(description="Стоимость всей строки в валюте расхода, строка-десятичное")

    @field_validator("quantity", "amount", mode="before", json_schema_input_type=str)
    @classmethod
    def validate_decimal_input(cls, value: object) -> str | Decimal:
        if isinstance(value, (str, Decimal)):
            return value
        raise ValueError("Ожидается десятичная строка")

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Нулевой символ недопустим")
        return value


class ExpensePositionInput(_ExpensePositionFields):
    """Новая позиция ручного расхода."""

    unit: _CatalogUnit = Field(default=None, description="Единица измерения из каталога")


class ExpensePositionCompatibleInput(_ExpensePositionFields):
    """Позиция с поддержкой прежних единиц при редактировании и повторе подтверждения."""

    unit: _LegacyUnit | None = Field(
        default=None,
        description="Единица из каталога; прежняя строка допустима для сохранённой позиции или повтора подтверждения",
    )

    @field_validator("unit")
    @classmethod
    def validate_unit(cls, value: str | None) -> str | None:
        if value and "\x00" in value:
            raise ValueError("Нулевой символ недопустим")
        return value or None


class ExpensePositionUpdate(ExpensePositionCompatibleInput):
    """Позиция в запросе замены состава расхода."""

    id: UUID | None = Field(default=None, description="Идентификатор существующей позиции, у новой отсутствует")

    @field_validator("id")
    @classmethod
    def reject_null_id(cls, value: UUID | None) -> UUID:
        if value is None:
            raise ValueError("У новой позиции идентификатор должен отсутствовать")
        return value


class ExpensePositionOut(BaseSchema):
    """Сохранённая позиция расхода."""

    id: UUID = Field(description="Идентификатор позиции")
    name: str = Field(description="Наименование товара или услуги")
    quantity: PositiveMoney = Field(description="Количество, строка-десятичное")
    unit: str | None = Field(description="Единица измерения из каталога или прежняя сохранённая строка")
    amount: _PositionAmount = Field(description="Стоимость всей строки в валюте расхода, строка-десятичное")

    @field_validator("unit")
    @classmethod
    def canonical_unit(cls, value: str | None) -> str | None:
        return normalize_expense_position_unit(value) or value

    @field_validator("quantity", "amount")
    @classmethod
    def strip_storage_scale(cls, value: Decimal) -> Decimal:
        return Decimal(0) if value.is_zero() else value.normalize()


class ExpensePreviewPosition(BaseSchema):
    """Предложенная позиция расхода из распознанного чека."""

    name: str = Field(description="Распознанное наименование")
    quantity: PositiveMoney | None = Field(description="Распознанное количество; null при неоднозначности")
    unit: str | None = Field(description="Распознанная единица измерения из каталога; null, если её нельзя определить")
    quantity_hint: str | None = Field(description="Исходное количество, если нужно исправить его вручную")
    amount: _PositionAmount | None = Field(description="Стоимость строки; null при отличии валюты чека от кошелька")
    source_amount: _PositionAmount = Field(description="Стоимость всей строки после скидки в валюте чека")

    @model_validator(mode="before")
    @classmethod
    def normalize_previous_unit(cls, data: object) -> object:
        if not isinstance(data, dict) or not isinstance(data.get("unit"), str):
            return data
        value = data["unit"]
        unit = normalize_expense_position_unit(value)
        if unit is None and value.strip() and not data.get("quantity_hint"):
            return {**data, "unit": None, "quantity_hint": f"{data.get('quantity') or ''} {value}".strip()}
        return {**data, "unit": unit}

    @field_validator("amount", "source_amount")
    @classmethod
    def canonicalize_zero(cls, value: Decimal | None) -> Decimal | None:
        return Decimal(0) if value is not None and value.is_zero() else value
