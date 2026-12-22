from uuid import UUID

from pydantic import Field

from ..baseschema import BaseSchema, Rate


class WalletRateOut(BaseSchema):
    """Средний курс валюты кошелька к валюте воркспейса."""

    workspace_currency_id: UUID = Field(description="Идентификатор валюты воркспейса")
    wallet_currency_id: UUID = Field(description="Идентификатор валюты кошелька")
    rate: Rate | None = Field(
        description="Средний курс: единиц валюты воркспейса за единицу валюты кошелька, строка-десятичное; "
        "null, если курс не определить"
    )
