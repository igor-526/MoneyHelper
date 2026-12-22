from decimal import Decimal
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

MONEY_MAX_DIGITS = 24
MONEY_DECIMAL_PLACES = 8
RATE_MAX_DIGITS = 28
RATE_DECIMAL_PLACES = 10


class BaseSchema(BaseModel):
    """Базовая схема проекта с чтением из атрибутов объектов."""

    model_config = ConfigDict(from_attributes=True, arbitrary_types_allowed=True)

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        super().__pydantic_init_subclass__(**kwargs)
        origin = cls.__pydantic_generic_metadata__["origin"]
        if origin is not None and cls.__doc__ is None:
            cls.__doc__ = origin.__doc__


Money = Annotated[
    Decimal,
    Field(max_digits=MONEY_MAX_DIGITS, decimal_places=MONEY_DECIMAL_PLACES, allow_inf_nan=False),
    PlainSerializer(lambda value: format(value, "f"), return_type=str, when_used="json"),
]

PositiveMoney = Annotated[Money, Field(gt=0)]

Rate = Annotated[
    Decimal,
    Field(max_digits=RATE_MAX_DIGITS, decimal_places=RATE_DECIMAL_PLACES, allow_inf_nan=False),
    PlainSerializer(lambda value: format(value, "f"), return_type=str, when_used="json"),
]
