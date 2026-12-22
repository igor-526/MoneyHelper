from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import Field

from core.entities import CategoryType

from ..baseschema import BaseSchema


class LegRecord(BaseSchema):
    """Нога операции с данными для построения аналитики."""

    wallet_id: UUID = Field(description="Идентификатор кошелька")
    category_id: UUID = Field(description="Идентификатор категории")
    currency_id: UUID = Field(description="Идентификатор валюты суммы")
    amount: Decimal = Field(description="Сумма в валюте ноги")
    category_type: CategoryType = Field(description="Тип категории: доход или расход")
    occurred_at: datetime = Field(description="Момент совершения операции")


class TopupLegRecord(BaseSchema):
    """Нога пополнения для расчёта курса."""

    transaction_id: UUID = Field(description="Идентификатор пополнения")
    currency_id: UUID = Field(description="Идентификатор валюты суммы")
    amount: Decimal = Field(description="Сумма в валюте ноги")


class DatedTopupLegRecord(TopupLegRecord):
    """Нога пополнения с кошельком и моментом операции."""

    wallet_id: UUID = Field(description="Идентификатор кошелька")
    occurred_at: datetime = Field(description="Момент пополнения")
