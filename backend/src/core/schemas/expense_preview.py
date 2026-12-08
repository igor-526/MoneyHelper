from typing import Annotated
from uuid import UUID

from pydantic import Field, model_validator

from core.schemas.base import Schema
from core.schemas.money import Money

PositiveMoney = Annotated[Money, Field(gt=0)]


class ExpensePreviewItem(Schema):
    category_id: UUID
    amount: Money
    auto_topup_amount: Money | None = None
    comment: str | None = None


class PreviewReceipt(Schema):
    id: str
    currency: str
    total: PositiveMoney
    wallet_amount: Money | None = None
    needs_clarification: bool = False


class ReceiptClarification(Schema):
    receipt_ids: list[str] = Field(min_length=1, max_length=3)
    amount: PositiveMoney


class RecognizedPosition(Schema):
    category_id: UUID
    amount: PositiveMoney
    description: str = Field(max_length=1000)


class RecognizedReceipt(Schema):
    id: str = Field(min_length=1, max_length=100)
    currency: str = Field(pattern=r"^[A-Z]{3,8}$")
    total: PositiveMoney
    positions: list[RecognizedPosition] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def validate_vnd_amounts(self) -> RecognizedReceipt:
        if self.currency == "VND":
            amounts = [self.total, *(position.amount for position in self.positions)]
            if any(amount != amount.to_integral_value() for amount in amounts):
                raise ValueError("Суммы в донгах должны быть целыми")
        return self


class RecognizedPayment(Schema):
    receipt_ids: list[str] = Field(min_length=1, max_length=3)
    currency: str
    amount: PositiveMoney


class RecognitionResult(Schema):
    receipts: list[RecognizedReceipt] = Field(min_length=1, max_length=3)
    payments: list[RecognizedPayment] = Field(default_factory=list, max_length=6)
