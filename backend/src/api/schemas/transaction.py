from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator

from api.schemas.file import FileAttachmentOut
from api.schemas.operation_filter import OperationIds
from api.schemas.tag_filter import TagList
from core.schemas import Money, PageParams, normalize_tags

COMMENT_MAX_LENGTH = 1000
MAX_ATTACHED_FILES = 20


def normalize_comment_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class TransactionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wallet_id: UUID
    category_id: UUID
    amount: Money = Field(gt=0)
    auto_topup_amount: Money | None = Field(default=None, gt=0)
    occurred_at: datetime | None = None
    exclude_from_analytics: bool = False
    comment: str | None = Field(default=None, max_length=COMMENT_MAX_LENGTH)
    tags: list[str] = Field(default_factory=list)
    file_ids: list[UUID] = Field(default_factory=list, max_length=MAX_ATTACHED_FILES)

    @field_validator("comment")
    @classmethod
    def normalize_comment(cls, value: str | None) -> str | None:
        return normalize_comment_text(value)

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        return list(normalize_tags(value))

    @field_validator("occurred_at")
    @classmethod
    def ensure_local_occurred_at(cls, value: datetime | None) -> datetime | None:
        from api.schemas.local_datetime import validate_local_datetime

        return validate_local_datetime(value)


TransactionUpdate = TransactionCreate


class TransactionLegOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    currency_id: UUID
    amount: Money


WorkspaceAmount = Annotated[Decimal, PlainSerializer(lambda value: format(value, "f"), return_type=str)]


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    wallet_id: UUID
    category_id: UUID
    legs: list[TransactionLegOut]
    occurred_at: datetime
    exclude_from_analytics: bool
    comment: str | None
    tags: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime | None
    auto_topup_amount: Money | None = None
    workspace_amount: WorkspaceAmount | None = None
    files: list[FileAttachmentOut] = Field(default_factory=list)


class TransactionListParams(PageParams):
    """`PageParams` с фильтрами списка операций.

    FastAPI разворачивает Pydantic-модель в отдельные query-параметры только когда она — единственный
    query-параметр обработчика, поэтому фильтры включены в саму модель пагинации (см. `CategoryListParams`).
    """

    wallet_id: UUID | None = None
    category_id: UUID | None = None
    wallet_ids: OperationIds | None = None
    category_ids: OperationIds | None = None
    comment_query: str | None = Field(default=None, max_length=1000)
    tags: TagList | None = None
    untagged: bool = False
    date_from: datetime | None = None
    date_to: datetime | None = None

    @field_validator("date_from", "date_to")
    @classmethod
    def ensure_local_range(cls, value: datetime | None) -> datetime | None:
        from api.schemas.local_datetime import validate_local_datetime

        return validate_local_datetime(value)
