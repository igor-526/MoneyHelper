from datetime import date
from typing import Annotated
from uuid import UUID

from pydantic import Field, model_validator

from core.schemas.base import Schema
from core.schemas.expense_preview import PositiveMoney
from core.schemas.money import Money


class ExtractedPosition(Schema):
    name: str = Field(min_length=1, max_length=300)
    quantity: str = Field(min_length=1, max_length=40)
    amount: Annotated[Money, Field(ge=0)]
    category_id: UUID | None = None


class ExtractedReceipt(Schema):
    currency: str = Field(pattern=r"^[A-Z]{3,8}$")
    occurred_at: date | None
    total: PositiveMoney
    positions: list[ExtractedPosition] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def validate_vnd_amounts(self) -> ExtractedReceipt:
        if self.currency == "VND":
            amounts = [self.total, *(position.amount for position in self.positions)]
            if any(amount != amount.to_integral_value() for amount in amounts):
                raise ValueError("Суммы в донгах должны быть целыми")
        return self


class PhotoExtraction(Schema):
    receipts: list[ExtractedReceipt] = Field(min_length=1, max_length=10)
