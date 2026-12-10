from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from pydantic import ConfigDict, Field

from core.schemas.base import Schema
from core.schemas.expense_batch_create import PositiveMoney
from core.schemas.expense_preview import ExpensePreviewItem
from core.schemas.money import Money
from core.services.expense_preview import ExpensePreviewContext


class ExpensePreviewJobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ExpensePreviewJobError(StrEnum):
    TIMEOUT = "timeout"
    UNAVAILABLE = "unavailable"
    INTERRUPTED = "interrupted"


class ExpensePreviewJobCreated(Schema):
    job_id: UUID


class ExpensePreviewJobState(ExpensePreviewJobCreated):
    status: ExpensePreviewJobStatus
    error_code: ExpensePreviewJobError | None = None
    created_at: datetime
    wallet_id: UUID | None
    wallet_amount: PositiveMoney | None


class ExpensePreviewJobRequest(Schema):
    wallet_id: UUID
    category_ids: list[UUID] = Field(default_factory=list)
    wallet_amount: PositiveMoney | None = None
    auto_topup_amount: PositiveMoney | None = Field(default=None, exclude_if=lambda amount: amount is None)


class ExpensePreviewJobFile(Schema):
    file_id: UUID
    storage_key: str
    content_type: str


class ExpensePreviewJobInput(Schema):
    request: ExpensePreviewJobRequest
    context: ExpensePreviewContext
    files: tuple[ExpensePreviewJobFile, ...]


class ExpensePreviewBlock(Schema):
    id: str
    occurred_at: date | None
    currency: str
    receipt_total: Money
    items: list[ExpensePreviewItem]
    needs_wallet_amount: bool


class ExpensePreviewOut(Schema):
    wallet_id: UUID
    wallet_amount: PositiveMoney | None
    currency: str
    blocks: list[ExpensePreviewBlock]
    warnings: list[str]
    auto_topup_amount: PositiveMoney | None = None
    auto_topup_currency: str | None = None


class ExpensePreviewJobResult(ExpensePreviewOut):
    auto_topup_category_id: UUID | None = None


class ExpensePreviewConfirmItem(Schema):
    model_config = ConfigDict(extra="forbid")

    category_id: UUID
    amount: PositiveMoney
    auto_topup_amount: PositiveMoney | None = Field(default=None, exclude_if=lambda amount: amount is None)
    comment: str | None = Field(default=None, max_length=1000)


class ExpensePreviewConfirmBlock(Schema):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=100)
    occurred_at: date
    wallet_amount: PositiveMoney
    items: list[ExpensePreviewConfirmItem] = Field(min_length=1)


class ExpensePreviewConfirm(Schema):
    model_config = ConfigDict(extra="forbid")

    blocks: list[ExpensePreviewConfirmBlock] = Field(min_length=1)
