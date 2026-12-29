from decimal import Decimal
from enum import StrEnum


class ExpensePositionUnit(StrEnum):
    """Единица измерения позиции расхода."""

    PIECE = "шт"
    PAIR = "пара"
    DOZEN = "дюж"
    SET = "компл"
    KIT = "набор"
    PACKAGE = "упак"
    PACK = "пач"
    BOX = "кор"
    BOTTLE = "бут"
    CAN = "банка"
    JAR = "баночка"
    BAG = "пакет"
    SACK = "мешок"
    TUBE = "туба"
    BLISTER = "блистер"
    AMPOULE = "амп"
    VIAL = "флак"
    CAPSULE = "капс"
    TABLET = "табл"
    DOSE = "доза"
    DROP = "капля"
    PORTION = "порц"
    SERVING = "подача"
    SLICE = "ломтик"
    GLASS = "стакан"
    CUP = "чашка"
    TEASPOON = "ч. л."
    TABLESPOON = "ст. л."
    BUNCH = "пучок"
    HEAD = "головка"
    CLOVE = "зубчик"
    LEAF = "листок"
    LOAF = "буханка"
    ROLL = "рулон"
    REEL = "катушка"
    SHEET = "лист"
    PAGE = "стр"
    COPY = "экз"
    PANEL = "панель"
    BOARD = "доска"
    PALLET = "поддон"
    BARREL = "бочка"
    CONTAINER = "контейнер"
    CARTON = "ящик"
    CRATE = "решётка"
    BLOCK = "блок"
    CUBE = "кубик"
    HANK = "моток"
    BALE = "тюк"
    MICROMETRE = "мкм"
    MILLIMETRE = "мм"
    CENTIMETRE = "см"
    DECIMETRE = "дм"
    METRE = "м"
    LINEAR_METRE = "пог. м"
    KILOMETRE = "км"
    INCH = "дюйм"
    FOOT = "фут"
    YARD = "ярд"
    MILE = "миля"
    NAUTICAL_MILE = "мор. миля"
    SQUARE_MILLIMETRE = "мм²"
    SQUARE_CENTIMETRE = "см²"
    SQUARE_DECIMETRE = "дм²"
    SQUARE_METRE = "м²"
    SQUARE_KILOMETRE = "км²"
    SQUARE_INCH = "дюйм²"
    SQUARE_FOOT = "фут²"
    ARE = "ар"
    HECTARE = "га"
    ACRE = "акр"
    CUBIC_MILLIMETRE = "мм³"
    CUBIC_CENTIMETRE = "см³"
    CUBIC_DECIMETRE = "дм³"
    CUBIC_METRE = "м³"
    MICROLITRE = "мкл"
    MILLILITRE = "мл"
    CENTILITRE = "сл"
    DECILITRE = "дл"
    LITRE = "л"
    HECTOLITRE = "гл"
    GALLON = "гал"
    QUART = "кварта"
    PINT = "пинта"
    FLUID_OUNCE = "жидк. унция"
    MICROGRAM = "мкг"
    MILLIGRAM = "мг"
    GRAM = "г"
    KILOGRAM = "кг"
    CENTNER = "ц"
    TONNE = "т"
    CARAT = "кар"
    OUNCE = "унция"
    POUND = "фунт"
    STONE = "стоун"
    SECOND = "с"
    MINUTE = "мин"
    HOUR = "ч"
    DAY = "сут"
    NIGHT = "ночь"
    WEEK = "нед"
    MONTH = "мес"
    QUARTER = "квартал"
    YEAR = "год"
    SESSION = "сеанс"
    VISIT = "визит"
    TRIP = "поездка"
    FLIGHT = "рейс"
    TICKET = "билет"
    SERVICE = "услуга"
    SHIFT = "смена"
    LESSON = "занятие"
    CLASS = "урок"
    SUBSCRIPTION = "подписка"
    PERSON = "чел"
    PLACE = "место"
    ORDER = "заказ"
    DELIVERY = "доставка"
    OPERATION = "операция"
    ITEM_OF_LAUNDRY = "вещь"
    WATT = "Вт"
    KILOWATT = "кВт"
    WATT_HOUR = "Вт·ч"
    KILOWATT_HOUR = "кВт·ч"
    MEGAWATT_HOUR = "МВт·ч"
    JOULE = "Дж"
    KILOJOULE = "кДж"
    KILOCALORIE = "ккал"
    BYTE = "Б"
    KILOBYTE = "КБ"
    MEGABYTE = "МБ"
    GIGABYTE = "ГБ"
    TERABYTE = "ТБ"
    KIBIBYTE = "КиБ"
    MEBIBYTE = "МиБ"
    GIBIBYTE = "ГиБ"
    TEBIBYTE = "ТиБ"
    MESSAGE = "сообщение"
    PERCENT = "%"


def _unit_key(value: str) -> str:
    return "".join(value.casefold().replace("ё", "е").rstrip(".").split())


_UNIT_BY_KEY = {_unit_key(unit): unit for unit in ExpensePositionUnit}
_ALIASES = {
    ExpensePositionUnit.PIECE: (
        "штука",
        "штуки",
        "штук",
        "pc",
        "pcs",
        "ea",
        "piece",
        "pieces",
        "cái",
        "chiếc",
        "个",
        "件",
    ),
    ExpensePositionUnit.PAIR: ("пар", "пары", "pair", "pairs", "đôi"),
    ExpensePositionUnit.DOZEN: ("дюжина", "дюжины", "dozen", "dz"),
    ExpensePositionUnit.SET: ("комплект", "комплекта", "комплектов", "set", "bộ"),
    ExpensePositionUnit.PACKAGE: ("упаковка", "упаковки", "упаковок", "package", "pkg", "gói"),
    ExpensePositionUnit.PACK: ("пачка", "пачки", "пачек", "pack", "pk"),
    ExpensePositionUnit.BOX: ("коробка", "коробки", "коробок", "box", "hộp"),
    ExpensePositionUnit.BOTTLE: ("бутылка", "бутылки", "бутылок", "bottle", "chai"),
    ExpensePositionUnit.CAN: ("банки", "банок", "can", "lon"),
    ExpensePositionUnit.JAR: ("баночки", "баночек", "jar", "lọ"),
    ExpensePositionUnit.BAG: ("пакеты", "пакетов", "bag", "túi"),
    ExpensePositionUnit.SACK: ("мешка", "мешков", "sack"),
    ExpensePositionUnit.CRATE: ("crate",),
    ExpensePositionUnit.PALLET: ("палета", "паллета", "pallet"),
    ExpensePositionUnit.BARREL: ("бочки", "бочек", "barrel", "bbl"),
    ExpensePositionUnit.ROLL: ("рулоны", "рулонов", "roll", "cuộn"),
    ExpensePositionUnit.SHEET: ("листа", "листов", "sheet"),
    ExpensePositionUnit.TUBE: ("тюбик", "тюбика", "тюбиков", "tube"),
    ExpensePositionUnit.BLISTER: ("блистера", "блистеров", "blister"),
    ExpensePositionUnit.AMPOULE: ("ампула", "ампулы", "ампул", "ampoule", "ampule"),
    ExpensePositionUnit.VIAL: ("флакон", "флакона", "флаконов", "vial"),
    ExpensePositionUnit.CAPSULE: ("капсула", "капсулы", "капсул", "capsule", "cap"),
    ExpensePositionUnit.TABLET: ("таблетка", "таблетки", "таблеток", "tablet", "tab"),
    ExpensePositionUnit.DOSE: ("дозы", "доз", "dose"),
    ExpensePositionUnit.DROP: ("капли", "капель", "drop"),
    ExpensePositionUnit.PORTION: ("порция", "порции", "порций", "portion", "phần"),
    ExpensePositionUnit.TEASPOON: ("чл", "ч.л", "чайная ложка", "tsp"),
    ExpensePositionUnit.TABLESPOON: ("стл", "ст.л", "столовая ложка", "tbsp"),
    ExpensePositionUnit.MICROGRAM: ("mcg", "µg", "μg", "ug", "микрограмм"),
    ExpensePositionUnit.MILLIGRAM: ("mg", "миллиграмм", "миллиграмма", "миллиграммов"),
    ExpensePositionUnit.GRAM: ("g", "gr", "гр", "грамм", "грамма", "граммов", "gram", "grams", "克"),
    ExpensePositionUnit.KILOGRAM: (
        "kg",
        "kilo",
        "кг",
        "кило",
        "килограмм",
        "килограмма",
        "килограммов",
        "кгм",
        "公斤",
        "千克",
    ),
    ExpensePositionUnit.TONNE: ("tonne", "тонна", "тонны", "тонн", "t"),
    ExpensePositionUnit.POUND: ("lb", "lbs", "pound", "фунта", "фунтов"),
    ExpensePositionUnit.OUNCE: ("oz", "ounce", "унции", "унций"),
    ExpensePositionUnit.FLUID_OUNCE: ("fl oz", "fluid ounce"),
    ExpensePositionUnit.CARAT: ("ct", "карат", "карата", "каратов"),
    ExpensePositionUnit.MICROLITRE: ("ul", "µl", "μl", "микролитр"),
    ExpensePositionUnit.MILLILITRE: ("ml", "миллилитр", "миллилитра", "миллилитров", "毫升"),
    ExpensePositionUnit.CENTILITRE: ("cl", "сантилитр"),
    ExpensePositionUnit.DECILITRE: ("dl", "децилитр"),
    ExpensePositionUnit.LITRE: (
        "l",
        "lt",
        "litre",
        "litres",
        "liter",
        "liters",
        "литр",
        "литра",
        "литров",
        "lít",
        "升",
    ),
    ExpensePositionUnit.GALLON: ("gal", "gallon", "галлон"),
    ExpensePositionUnit.QUART: ("qt", "quart"),
    ExpensePositionUnit.PINT: ("pt", "pint"),
    ExpensePositionUnit.MICROMETRE: ("µm", "μm", "um", "микрон", "микрометр"),
    ExpensePositionUnit.MILLIMETRE: ("mm", "миллиметр", "миллиметра", "миллиметров"),
    ExpensePositionUnit.CENTIMETRE: ("cm", "сантиметр", "сантиметра", "сантиметров"),
    ExpensePositionUnit.DECIMETRE: ("dm", "дециметр"),
    ExpensePositionUnit.METRE: ("m", "метр", "метра", "метров", "metre", "meter", "米"),
    ExpensePositionUnit.LINEAR_METRE: ("пог м", "погонный метр"),
    ExpensePositionUnit.KILOMETRE: ("km", "километр", "километра", "километров"),
    ExpensePositionUnit.INCH: ("in", "inch", "дюйма", "дюймов", '"', "″"),
    ExpensePositionUnit.FOOT: ("ft", "feet", "foot", "фута", "футов", "'", "′"),
    ExpensePositionUnit.YARD: ("yd", "yard"),
    ExpensePositionUnit.MILE: ("mi", "mile", "мили", "миль"),
    ExpensePositionUnit.SQUARE_MILLIMETRE: ("мм2", "мм^2", "mm2", "mm²", "mm^2"),
    ExpensePositionUnit.SQUARE_CENTIMETRE: ("см2", "см^2", "cm2", "cm²", "cm^2"),
    ExpensePositionUnit.SQUARE_DECIMETRE: ("дм2", "дм^2", "dm2", "dm²", "dm^2"),
    ExpensePositionUnit.SQUARE_METRE: ("м2", "м^2", "кв м", "кв. м", "m2", "m²", "m^2", "квадратный метр"),
    ExpensePositionUnit.SQUARE_KILOMETRE: ("км2", "км^2", "km2", "km²", "km^2"),
    ExpensePositionUnit.SQUARE_INCH: ("in2", "in²", "in^2"),
    ExpensePositionUnit.SQUARE_FOOT: ("ft2", "ft²", "ft^2", "sq ft"),
    ExpensePositionUnit.CUBIC_MILLIMETRE: ("мм3", "мм^3", "mm3", "mm³", "mm^3"),
    ExpensePositionUnit.CUBIC_CENTIMETRE: ("см3", "см^3", "cm3", "cm³", "cm^3", "cc"),
    ExpensePositionUnit.CUBIC_DECIMETRE: ("дм3", "дм^3", "dm3", "dm³", "dm^3"),
    ExpensePositionUnit.CUBIC_METRE: ("м3", "м^3", "куб м", "куб. м", "m3", "m³", "m^3", "кубический метр"),
    ExpensePositionUnit.HECTARE: ("ha", "гектар"),
    ExpensePositionUnit.ACRE: ("acre", "acres"),
    ExpensePositionUnit.SECOND: ("s", "sec", "сек", "секунда", "секунды", "секунд"),
    ExpensePositionUnit.MINUTE: ("min", "минута", "минуты", "минут"),
    ExpensePositionUnit.HOUR: ("h", "hr", "hour", "час", "часа", "часов"),
    ExpensePositionUnit.DAY: ("d", "day", "days", "день", "дня", "дней", "сутки", "суток"),
    ExpensePositionUnit.WEEK: ("week", "неделя", "недели", "недель"),
    ExpensePositionUnit.MONTH: ("month", "месяц", "месяца", "месяцев"),
    ExpensePositionUnit.YEAR: ("year", "года", "лет"),
    ExpensePositionUnit.PERSON: ("person", "человек", "человека", "человеков"),
    ExpensePositionUnit.WATT: ("w", "ватт"),
    ExpensePositionUnit.KILOWATT: ("kw", "киловатт"),
    ExpensePositionUnit.WATT_HOUR: ("wh", "втч", "вт*ч", "вт-ч", "ватт-час"),
    ExpensePositionUnit.KILOWATT_HOUR: ("kwh", "квтч", "квт*ч", "квт-ч", "киловатт-час"),
    ExpensePositionUnit.MEGAWATT_HOUR: ("mwh", "мвтч", "мвт*ч", "мвт-ч", "мегаватт-час"),
    ExpensePositionUnit.JOULE: ("j", "джоуль"),
    ExpensePositionUnit.KILOJOULE: ("kj", "килоджоуль"),
    ExpensePositionUnit.KILOCALORIE: ("kcal", "килокалория"),
    ExpensePositionUnit.BYTE: ("b", "byte", "байт"),
    ExpensePositionUnit.KILOBYTE: ("kb", "килобайт"),
    ExpensePositionUnit.MEGABYTE: ("mb", "мегабайт"),
    ExpensePositionUnit.GIGABYTE: ("gb", "гигабайт"),
    ExpensePositionUnit.TERABYTE: ("tb", "терабайт"),
    ExpensePositionUnit.KIBIBYTE: ("kib", "кибибайт"),
    ExpensePositionUnit.MEBIBYTE: ("mib", "мебибайт"),
    ExpensePositionUnit.GIBIBYTE: ("gib", "гибибайт"),
    ExpensePositionUnit.TEBIBYTE: ("tib", "тебибайт"),
    ExpensePositionUnit.PERCENT: ("процент", "процента", "процентов", "percent"),
}
_UNIT_BY_KEY.update({_unit_key(alias): unit for unit, aliases in _ALIASES.items() for alias in aliases})


def normalize_expense_position_unit(value: str | None) -> ExpensePositionUnit | None:
    return _UNIT_BY_KEY.get(_unit_key(value)) if value else None


def _d(value: str) -> Decimal:
    return Decimal(value)


_UNIT_CONVERSIONS: dict[ExpensePositionUnit, tuple[str, Decimal]] = {
    ExpensePositionUnit.MICROGRAM: ("кг", _d("0.000000001")),
    ExpensePositionUnit.MILLIGRAM: ("кг", _d("0.000001")),
    ExpensePositionUnit.GRAM: ("кг", _d("0.001")),
    ExpensePositionUnit.KILOGRAM: ("кг", _d("1")),
    ExpensePositionUnit.CENTNER: ("кг", _d("100")),
    ExpensePositionUnit.TONNE: ("кг", _d("1000")),
    ExpensePositionUnit.CARAT: ("кг", _d("0.0002")),
    ExpensePositionUnit.OUNCE: ("кг", _d("0.028349523125")),
    ExpensePositionUnit.POUND: ("кг", _d("0.45359237")),
    ExpensePositionUnit.STONE: ("кг", _d("6.35029318")),
    ExpensePositionUnit.MICROLITRE: ("л", _d("0.000001")),
    ExpensePositionUnit.MILLILITRE: ("л", _d("0.001")),
    ExpensePositionUnit.CENTILITRE: ("л", _d("0.01")),
    ExpensePositionUnit.DECILITRE: ("л", _d("0.1")),
    ExpensePositionUnit.LITRE: ("л", _d("1")),
    ExpensePositionUnit.HECTOLITRE: ("л", _d("100")),
    ExpensePositionUnit.CUBIC_MILLIMETRE: ("л", _d("0.000001")),
    ExpensePositionUnit.CUBIC_CENTIMETRE: ("л", _d("0.001")),
    ExpensePositionUnit.CUBIC_DECIMETRE: ("л", _d("1")),
    ExpensePositionUnit.CUBIC_METRE: ("л", _d("1000")),
    ExpensePositionUnit.GALLON: ("л", _d("3.785411784")),
    ExpensePositionUnit.QUART: ("л", _d("0.946352946")),
    ExpensePositionUnit.PINT: ("л", _d("0.473176473")),
    ExpensePositionUnit.FLUID_OUNCE: ("л", _d("0.0295735295625")),
    ExpensePositionUnit.PIECE: ("шт", _d("1")),
    ExpensePositionUnit.PAIR: ("шт", _d("2")),
    ExpensePositionUnit.DOZEN: ("шт", _d("12")),
    ExpensePositionUnit.MICROMETRE: ("м", _d("0.000001")),
    ExpensePositionUnit.MILLIMETRE: ("м", _d("0.001")),
    ExpensePositionUnit.CENTIMETRE: ("м", _d("0.01")),
    ExpensePositionUnit.DECIMETRE: ("м", _d("0.1")),
    ExpensePositionUnit.METRE: ("м", _d("1")),
    ExpensePositionUnit.LINEAR_METRE: ("м", _d("1")),
    ExpensePositionUnit.KILOMETRE: ("м", _d("1000")),
    ExpensePositionUnit.INCH: ("м", _d("0.0254")),
    ExpensePositionUnit.FOOT: ("м", _d("0.3048")),
    ExpensePositionUnit.YARD: ("м", _d("0.9144")),
    ExpensePositionUnit.MILE: ("м", _d("1609.344")),
    ExpensePositionUnit.NAUTICAL_MILE: ("м", _d("1852")),
    ExpensePositionUnit.SQUARE_MILLIMETRE: ("м²", _d("0.000001")),
    ExpensePositionUnit.SQUARE_CENTIMETRE: ("м²", _d("0.0001")),
    ExpensePositionUnit.SQUARE_DECIMETRE: ("м²", _d("0.01")),
    ExpensePositionUnit.SQUARE_METRE: ("м²", _d("1")),
    ExpensePositionUnit.SQUARE_KILOMETRE: ("м²", _d("1000000")),
    ExpensePositionUnit.SQUARE_INCH: ("м²", _d("0.00064516")),
    ExpensePositionUnit.SQUARE_FOOT: ("м²", _d("0.09290304")),
    ExpensePositionUnit.ARE: ("м²", _d("100")),
    ExpensePositionUnit.HECTARE: ("м²", _d("10000")),
    ExpensePositionUnit.ACRE: ("м²", _d("4046.8564224")),
    ExpensePositionUnit.WATT_HOUR: ("кВт·ч", _d("0.001")),
    ExpensePositionUnit.KILOWATT_HOUR: ("кВт·ч", _d("1")),
    ExpensePositionUnit.MEGAWATT_HOUR: ("кВт·ч", _d("1000")),
    ExpensePositionUnit.JOULE: ("кВт·ч", _d("1") / _d("3600000")),
    ExpensePositionUnit.KILOJOULE: ("кВт·ч", _d("1") / _d("3600")),
    ExpensePositionUnit.KILOCALORIE: ("ккал", _d("1")),
    ExpensePositionUnit.WATT: ("кВт", _d("0.001")),
    ExpensePositionUnit.KILOWATT: ("кВт", _d("1")),
    ExpensePositionUnit.BYTE: ("ГБ", _d("0.000000001")),
    ExpensePositionUnit.KILOBYTE: ("ГБ", _d("0.000001")),
    ExpensePositionUnit.MEGABYTE: ("ГБ", _d("0.001")),
    ExpensePositionUnit.GIGABYTE: ("ГБ", _d("1")),
    ExpensePositionUnit.TERABYTE: ("ГБ", _d("1000")),
    ExpensePositionUnit.KIBIBYTE: ("ГБ", Decimal(1024) / Decimal(1_000_000_000)),
    ExpensePositionUnit.MEBIBYTE: ("ГБ", Decimal(1024**2) / Decimal(1_000_000_000)),
    ExpensePositionUnit.GIBIBYTE: ("ГБ", Decimal(1024**3) / Decimal(1_000_000_000)),
    ExpensePositionUnit.TEBIBYTE: ("ГБ", Decimal(1024**4) / Decimal(1_000_000_000)),
    ExpensePositionUnit.SECOND: ("ч", _d("1") / _d("3600")),
    ExpensePositionUnit.MINUTE: ("ч", _d("1") / _d("60")),
    ExpensePositionUnit.HOUR: ("ч", _d("1")),
    ExpensePositionUnit.DAY: ("ч", _d("24")),
    ExpensePositionUnit.WEEK: ("ч", _d("168")),
}


def unit_kind_of(unit: str | None) -> str | None:
    if not unit:
        return None
    parsed = normalize_expense_position_unit(unit)
    if parsed is None:
        return unit
    conversion = _UNIT_CONVERSIONS.get(parsed)
    return conversion[0] if conversion is not None else parsed.value


def convert_quantity(unit: str | None, quantity: Decimal) -> tuple[str, Decimal] | None:
    kind = unit_kind_of(unit)
    if kind is None or unit is None:
        return None
    parsed = normalize_expense_position_unit(unit)
    factor = _UNIT_CONVERSIONS[parsed][1] if parsed is not None and parsed in _UNIT_CONVERSIONS else Decimal("1")
    return kind, quantity * factor


def known_unit_kinds() -> frozenset[str]:
    kinds = {kind for kind, _ in _UNIT_CONVERSIONS.values()}
    kinds.update(unit.value for unit in ExpensePositionUnit if unit not in _UNIT_CONVERSIONS)
    return frozenset(kinds)
