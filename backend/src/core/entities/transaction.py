from datetime import datetime
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from .base import Entity, TimestampMixin
from .expense_position import ExpensePosition
from .file import FileAttachment

OPERATION_TIMEZONE = ZoneInfo("Asia/Shanghai")


class TransactionLeg(BaseModel):
    """Нога операции: сумма в одной из валют."""

    currency_id: UUID = Field(description="Идентификатор валюты суммы")
    amount: Decimal = Field(description="Сумма в этой валюте")


class Transaction(Entity, TimestampMixin):
    """Операция по кошельку: расход или пополнение."""

    workspace_id: UUID = Field(description="Идентификатор воркспейса")
    wallet_id: UUID = Field(description="Идентификатор кошелька")
    category_id: UUID = Field(description="Идентификатор категории")
    legs: tuple[TransactionLeg, ...] = Field(description="Суммы операции по валютам")
    occurred_at: datetime = Field(description="Момент совершения операции")
    comment: str | None = Field(default=None, description="Комментарий к операции")
    tags: tuple[str, ...] = Field(default=(), description="Нормализованные теги операции")
    exclude_from_analytics: bool = Field(default=False, description="Исключить операцию из аналитики")
    linked_expense_id: UUID | None = Field(
        default=None, description="Идентификатор расхода, для которого создано автопополнение"
    )
    auto_topup_amount: Decimal | None = Field(
        default=None, description="Сумма связанного автопополнения в валюте воркспейса"
    )
    workspace_amount: Decimal | None = Field(default=None, description="Сумма операции в валюте воркспейса")
    files: tuple[FileAttachment, ...] = Field(default=(), description="Прикреплённые файлы")
    positions: tuple[ExpensePosition, ...] = Field(default=(), description="Позиции расхода в порядке ввода")

    def amount_in(self, currency_id: UUID) -> Decimal | None:
        return next((leg.amount for leg in self.legs if leg.currency_id == currency_id), None)
