from collections import defaultdict
from decimal import Decimal
from uuid import uuid4

import pytest

from core.entities import (
    Currency,
    ExpensePosition,
    ExpensePositionUnit,
    convert_quantity,
    normalize_expense_position_unit,
    unit_kind_of,
)
from core.entities.expense_position_unit import _ALIASES, _unit_key
from core.exceptions import ClientError
from core.schemas.api import ExpensePositionUpdate, ExpensePreviewPosition
from core.services import ExpensePositionService


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("кг", ExpensePositionUnit.KILOGRAM),
        (" KG ", ExpensePositionUnit.KILOGRAM),
        ("Килограмм", ExpensePositionUnit.KILOGRAM),
        ("Шт.", ExpensePositionUnit.PIECE),
        ("pcs", ExpensePositionUnit.PIECE),
        ("кв. м", ExpensePositionUnit.SQUARE_METRE),
        ("ч.л.", ExpensePositionUnit.TEASPOON),
        ("кВт*ч", ExpensePositionUnit.KILOWATT_HOUR),
        ("решетка", ExpensePositionUnit.CRATE),
        ("бобина", None),
        ("", None),
        (None, None),
    ],
)
def test_normalize_expense_position_unit(raw: str | None, expected: ExpensePositionUnit | None) -> None:
    assert normalize_expense_position_unit(raw) == expected


@pytest.mark.parametrize(
    ("unit", "quantity", "kind", "converted"),
    [
        ("г", Decimal("500"), "кг", Decimal("0.5")),
        ("кг", Decimal("1"), "кг", Decimal("1")),
        ("мл", Decimal("250"), "л", Decimal("0.25")),
        ("гал", Decimal("1"), "л", Decimal("3.785411784")),
        ("пара", Decimal("2"), "шт", Decimal("4")),
        ("дюж", Decimal("1"), "шт", Decimal("12")),
        ("см", Decimal("50"), "м", Decimal("0.5")),
        ("м²", Decimal("2"), "м²", Decimal("2")),
        ("Вт", Decimal("1500"), "кВт", Decimal("1.5")),
        ("ккал", Decimal("100"), "ккал", Decimal("100")),
        ("кВт·ч", Decimal("2"), "кВт·ч", Decimal("2")),
        ("МБ", Decimal("500"), "ГБ", Decimal("0.5")),
        ("мин", Decimal("60"), "ч", Decimal("1")),
        ("упак", Decimal("3"), "упак", Decimal("3")),
        ("мес", Decimal("1"), "мес", Decimal("1")),
    ],
)
def test_convert_quantity(unit: str, quantity: Decimal, kind: str, converted: Decimal) -> None:
    assert convert_quantity(unit, quantity) == (kind, converted)


def test_package_is_not_pieces_and_missing_unit_has_no_kind() -> None:
    assert unit_kind_of("упак") == "упак"
    assert unit_kind_of("шт") == "шт"
    assert convert_quantity(None, Decimal("1")) is None
    assert unit_kind_of(None) is None


def test_unit_catalog_keys_are_unambiguous() -> None:
    units_by_key = defaultdict(set)
    for unit in ExpensePositionUnit:
        units_by_key[_unit_key(unit)].add(unit)
    for unit, aliases in _ALIASES.items():
        for alias in aliases:
            units_by_key[_unit_key(alias)].add(unit)
    assert {key: units for key, units in units_by_key.items() if len(units) > 1} == {}
    assert all(len(unit) <= 40 for unit in ExpensePositionUnit)


async def test_prepare_keeps_previous_unit_only_for_same_position() -> None:
    rub = Currency(id=uuid4(), code="RUB", name="RUB", decimal_places=2)
    saved = ExpensePosition(name="Плёнка", quantity=Decimal(1), unit="бобина", amount=Decimal(5))
    row = {"name": "Плёнка", "quantity": "2", "unit": "бобина", "amount": "9"}

    class _Products:
        async def resolve_product_ids(self, workspace_id: object, names: object) -> dict[str, object]:
            return {}

        async def list_by_transaction_ids(self, workspace_id: object, transaction_ids: object) -> dict[object, tuple]:
            return {}

        async def replace(self, *args: object, **kwargs: object) -> None:
            return None

    service = ExpensePositionService(_Products())  # type: ignore[arg-type]

    async def prepare(**changes: object) -> tuple[ExpensePosition, ...]:
        return await service.prepare(uuid4(), [ExpensePositionUpdate.model_validate({**row, **changes})], rub, [saved])

    (kept,) = await prepare(id=str(saved.id))
    assert (kept.id, kept.unit, kept.quantity) == (saved.id, "бобина", Decimal(2))
    (catalog,) = await prepare(id=str(saved.id), unit="штука")
    assert catalog.unit == ExpensePositionUnit.PIECE
    with pytest.raises(ClientError, match="из каталога"):
        await prepare()
    with pytest.raises(ClientError, match="из каталога"):
        await prepare(id=str(saved.id), unit="рулончик")


def test_previous_preview_unit_is_normalized_or_moved_to_hint() -> None:
    base = {"name": "Чай", "quantity": "0.35", "quantity_hint": None, "amount": "4", "source_amount": "4"}
    known = ExpensePreviewPosition.model_validate({**base, "unit": "килограмм"})
    assert (known.unit, known.quantity_hint) == (ExpensePositionUnit.KILOGRAM, None)
    unknown = ExpensePreviewPosition.model_validate({**base, "unit": "бобина"})
    assert (unknown.unit, unknown.quantity, unknown.quantity_hint) == (None, Decimal("0.35"), "0.35 бобина")
