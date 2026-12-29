from typing import Annotated

from pydantic import Field

from ..baseschema import BaseSchema


class ExpensePositionUnitOut(BaseSchema):
    """Публичная запись справочника единиц измерения."""

    code: str = Field(description="Код единицы")
    label: str = Field(description="Подпись единицы")
    aliases: tuple[str, ...] = Field(description="Варианты написания")
    base_code: str = Field(description="Код базовой единицы")
    factor: Annotated[str, Field(description="Точный коэффициент пересчёта в базовую единицу")]
