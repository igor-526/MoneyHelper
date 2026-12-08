from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import Field

from core.schemas.base import Schema
from core.schemas.money import Money

PositiveMoney = Annotated[Money, Field(gt=0)]


class ExpenseBatchItem(Schema):
    category_id: UUID
    amount: PositiveMoney
    auto_topup_amount: PositiveMoney | None = None
    comment: str | None = Field(default=None, max_length=1000)


class ExpenseBatchCreate(Schema):
    wallet_id: UUID
    occurred_at: datetime
    items: list[ExpenseBatchItem] = Field(min_length=1)
