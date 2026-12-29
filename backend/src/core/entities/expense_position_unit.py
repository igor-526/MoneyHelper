import json
from decimal import Decimal
from pathlib import Path

from pydantic import Field

from .base import Entity


def _unit_key(value: str) -> str:
    return "".join(value.casefold().replace("ё", "е").rstrip(".").split())


class ExpensePositionUnitEntry(Entity):
    """Запись справочника единиц измерения."""

    code: str = Field(min_length=1, max_length=32, description="Код единицы")
    label: str = Field(min_length=1, max_length=100, description="Подпись единицы")
    aliases: tuple[str, ...] = Field(description="Прежние варианты написания")
    base_code: str = Field(description="Код базовой единицы")
    factor: Decimal = Field(gt=0, allow_inf_nan=False, description="Коэффициент пересчёта в базовую единицу")


EXPENSE_POSITION_UNIT_SEED = Path(__file__).parents[2] / "seeds" / "expense_position_units.json"


def _catalog_by_key(entries: list[ExpensePositionUnitEntry]) -> dict[str, ExpensePositionUnitEntry]:
    by_code = {unit.code: unit for unit in entries}
    if len(by_code) != len(entries) or len({unit.id for unit in entries}) != len(entries):
        raise ValueError("Повтор кода или идентификатора единицы")
    result: dict[str, ExpensePositionUnitEntry] = {}
    for unit in entries:
        base = by_code[unit.base_code]
        if base.code != base.base_code or base.factor != 1:
            raise ValueError("Некорректная базовая единица")
        for alias in (unit.code, *unit.aliases):
            key = _unit_key(alias)
            if not key or (key in result and result[key] != unit):
                raise ValueError("Неоднозначный псевдоним единицы")
            result[key] = unit
    return result


_CATALOG = _catalog_by_key(
    [
        ExpensePositionUnitEntry.model_validate(row)
        for row in json.loads(EXPENSE_POSITION_UNIT_SEED.read_text(encoding="utf-8"))
    ]
)


def normalize_expense_position_unit(value: str | None) -> str | None:
    unit = _CATALOG.get(_unit_key(value)) if value else None
    return unit.code if unit is not None else None


def unit_kind_of(unit: str | None) -> str | None:
    if not unit:
        return None
    parsed = _CATALOG.get(_unit_key(unit))
    return parsed.base_code if parsed is not None else unit


def convert_quantity(unit: str | None, quantity: Decimal) -> tuple[str, Decimal] | None:
    if not unit:
        return None
    parsed = _CATALOG.get(_unit_key(unit))
    return (parsed.base_code, quantity * parsed.factor) if parsed is not None else (unit, quantity)


def known_unit_kinds() -> frozenset[str]:
    return frozenset(unit.base_code for unit in _CATALOG.values())
