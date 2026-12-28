from decimal import Decimal

from pydantic import Field

from .base import Entity

EXPENSE_POSITION_NAME_LENGTH = 300
EXPENSE_POSITION_UNIT_LENGTH = 40
MAX_EXPENSE_POSITIONS = 15_000


class ExpensePosition(Entity):
    """Позиция расхода с полной стоимостью после скидки."""

    name: str = Field(description="Наименование товара или услуги")
    quantity: Decimal = Field(description="Положительное количество")
    unit: str | None = Field(description="Единица измерения, если задана")
    amount: Decimal = Field(description="Стоимость всей строки в валюте расхода")
