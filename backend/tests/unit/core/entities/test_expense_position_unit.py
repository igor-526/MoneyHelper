import json
from collections import defaultdict
from decimal import Decimal
from uuid import uuid4

import pytest

from core.entities import (
    EXPENSE_POSITION_UNIT_SEED,
    Currency,
    ExpensePosition,
    convert_quantity,
    normalize_expense_position_unit,
    unit_kind_of,
)
from core.entities.expense_position_unit import _CATALOG, _unit_key
from core.exceptions import ClientError
from core.schemas.api import ExpensePositionUpdate, ExpensePreviewPosition
from core.services import ExpensePositionService

_LEGACY_UNIT_LABELS = {
    "шт": "Штука",
    "пара": "Пара",
    "дюж": "Дюжина",
    "компл": "Комплект",
    "набор": "Набор",
    "упак": "Упаковка",
    "пач": "Пачка",
    "кор": "Коробка",
    "бут": "Бутылка",
    "банка": "Банка",
    "баночка": "Баночка",
    "пакет": "Пакет",
    "мешок": "Мешок",
    "туба": "Туба",
    "блистер": "Блистер",
    "амп": "Ампула",
    "флак": "Флакон",
    "капс": "Капсула",
    "табл": "Таблетка",
    "доза": "Доза",
    "капля": "Капля",
    "порц": "Порция",
    "подача": "Подача",
    "ломтик": "Ломтик",
    "стакан": "Стакан",
    "чашка": "Чашка",
    "ч. л.": "Чайная ложка",
    "ст. л.": "Столовая ложка",
    "пучок": "Пучок",
    "головка": "Головка",
    "зубчик": "Зубчик",
    "листок": "Листок",
    "буханка": "Буханка",
    "рулон": "Рулон",
    "катушка": "Катушка",
    "лист": "Лист",
    "стр": "Страница",
    "экз": "Экземпляр",
    "панель": "Панель",
    "доска": "Доска",
    "поддон": "Поддон",
    "бочка": "Бочка",
    "контейнер": "Контейнер",
    "ящик": "Ящик",
    "решётка": "Решётка",
    "блок": "Блок",
    "кубик": "Кубик",
    "моток": "Моток",
    "тюк": "Тюк",
    "мкм": "Микрометр",
    "мм": "Миллиметр",
    "см": "Сантиметр",
    "дм": "Дециметр",
    "м": "Метр",
    "пог. м": "Погонный метр",
    "км": "Километр",
    "дюйм": "Дюйм",
    "фут": "Фут",
    "ярд": "Ярд",
    "миля": "Миля",
    "мор. миля": "Морская миля",
    "мм²": "Квадратный миллиметр",
    "см²": "Квадратный сантиметр",
    "дм²": "Квадратный дециметр",
    "м²": "Квадратный метр",
    "км²": "Квадратный километр",
    "дюйм²": "Квадратный дюйм",
    "фут²": "Квадратный фут",
    "ар": "Ар",
    "га": "Гектар",
    "акр": "Акр",
    "мм³": "Кубический миллиметр",
    "см³": "Кубический сантиметр",
    "дм³": "Кубический дециметр",
    "м³": "Кубический метр",
    "мкл": "Микролитр",
    "мл": "Миллилитр",
    "сл": "Сантилитр",
    "дл": "Децилитр",
    "л": "Литр",
    "гл": "Гектолитр",
    "гал": "Галлон",
    "кварта": "Кварта",
    "пинта": "Пинта",
    "жидк. унция": "Жидкая унция",
    "мкг": "Микрограмм",
    "мг": "Миллиграмм",
    "г": "Грамм",
    "кг": "Килограмм",
    "ц": "Центнер",
    "т": "Тонна",
    "кар": "Карат",
    "унция": "Унция",
    "фунт": "Фунт",
    "стоун": "Стоун",
    "с": "Секунда",
    "мин": "Минута",
    "ч": "Час",
    "сут": "Сутки",
    "ночь": "Ночь",
    "нед": "Неделя",
    "мес": "Месяц",
    "квартал": "Квартал",
    "год": "Год",
    "сеанс": "Сеанс",
    "визит": "Визит",
    "поездка": "Поездка",
    "рейс": "Рейс",
    "билет": "Билет",
    "услуга": "Услуга",
    "смена": "Смена",
    "занятие": "Занятие",
    "урок": "Урок",
    "подписка": "Подписка",
    "чел": "Человек",
    "место": "Место",
    "заказ": "Заказ",
    "доставка": "Доставка",
    "операция": "Операция",
    "вещь": "Вещь",
    "Вт": "Ватт",
    "кВт": "Киловатт",
    "Вт·ч": "Ватт-час",
    "кВт·ч": "Киловатт-час",
    "МВт·ч": "Мегаватт-час",
    "Дж": "Джоуль",
    "кДж": "Килоджоуль",
    "ккал": "Килокалория",
    "Б": "Байт",
    "КБ": "Килобайт",
    "МБ": "Мегабайт",
    "ГБ": "Гигабайт",
    "ТБ": "Терабайт",
    "КиБ": "Кибибайт",
    "МиБ": "Мебибайт",
    "ГиБ": "Гибибайт",
    "ТиБ": "Тебибайт",
    "сообщение": "Сообщение",
    "%": "Процент",
}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("кг", "кг"),
        (" KG ", "кг"),
        ("Килограмм", "кг"),
        ("Шт.", "шт"),
        ("pcs", "шт"),
        ("кв. м", "м²"),
        ("ч.л.", "ч. л."),
        ("кВт*ч", "кВт·ч"),
        ("решетка", "решётка"),
        ("бобина", None),
        ("", None),
        (None, None),
    ],
)
def test_normalize_expense_position_unit(raw: str | None, expected: str | None) -> None:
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


def test_unit_catalog_keeps_legacy_labels() -> None:
    rows = json.loads(EXPENSE_POSITION_UNIT_SEED.read_text(encoding="utf-8"))
    assert len(_LEGACY_UNIT_LABELS) == 139
    assert {row["code"]: row["label"] for row in rows} == _LEGACY_UNIT_LABELS


def test_unit_catalog_keys_are_unambiguous() -> None:
    units_by_key: defaultdict[str, set[str]] = defaultdict(set)
    for entry in _CATALOG.values():
        for alias in (entry.code, *entry.aliases):
            units_by_key[_unit_key(alias)].add(entry.code)
    assert {key: units for key, units in units_by_key.items() if len(units) > 1} == {}
    assert all(len(code) <= 40 for codes in units_by_key.values() for code in codes)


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
    assert catalog.unit == "шт"
    with pytest.raises(ClientError, match="из каталога"):
        await prepare()
    with pytest.raises(ClientError, match="из каталога"):
        await prepare(id=str(saved.id), unit="рулончик")


def test_previous_preview_unit_is_normalized_or_moved_to_hint() -> None:
    base = {"name": "Чай", "quantity": "0.35", "quantity_hint": None, "amount": "4", "source_amount": "4"}
    known = ExpensePreviewPosition.model_validate({**base, "unit": "килограмм"})
    assert (known.unit, known.quantity_hint) == ("кг", None)
    unknown = ExpensePreviewPosition.model_validate({**base, "unit": "бобина"})
    assert (unknown.unit, unknown.quantity, unknown.quantity_hint) == (None, Decimal("0.35"), "0.35 бобина")
