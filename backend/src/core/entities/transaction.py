from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from core.entities.base import Entity, TimestampMixin
from core.entities.file import FileAttachment


class TransactionLeg(BaseModel):
    currency_id: UUID
    amount: Decimal


class Transaction(Entity, TimestampMixin):
    workspace_id: UUID
    wallet_id: UUID
    category_id: UUID
    legs: tuple[TransactionLeg, ...]
    occurred_at: datetime
    comment: str | None = None
    tags: tuple[str, ...] = ()
    exclude_from_analytics: bool = False
    linked_expense_id: UUID | None = None
    auto_topup_amount: Decimal | None = None
    workspace_amount: Decimal | None = None
    files: tuple[FileAttachment, ...] = ()
