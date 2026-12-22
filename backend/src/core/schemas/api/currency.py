from uuid import UUID

from pydantic import Field

from ..baseschema import BaseSchema


class CurrencyOut(BaseSchema):
    """Валюта из справочника."""

    id: UUID = Field(description="Идентификатор валюты")
    code: str = Field(description="Буквенный код валюты, например RUB")
    name: str = Field(description="Название валюты")
    decimal_places: int = Field(description="Число знаков после запятой в суммах этой валюты")
