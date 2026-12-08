from datetime import datetime
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator

from api.schemas.local_datetime import validate_local_datetime
from api.schemas.transaction import normalize_comment_text
from core.schemas.base import Schema
from core.schemas.expense_batch_create import ExpenseBatchCreate, ExpenseBatchItem


class ExpenseBatchItemInput(ExpenseBatchItem):
    model_config = ConfigDict(extra="forbid")

    @field_validator("comment")
    @classmethod
    def normalize_comment(cls, value: str | None) -> str | None:
        return normalize_comment_text(value)


class ExpenseBatchCreateInput(ExpenseBatchCreate):
    model_config = ConfigDict(extra="forbid")

    items: list[ExpenseBatchItem] = Field(min_length=1)

    @field_validator("occurred_at")
    @classmethod
    def ensure_local_occurred_at(cls, value: datetime) -> datetime:
        validate_local_datetime(value)
        return value

    @field_validator("items", mode="before")
    @classmethod
    def parse_items(cls, value: object) -> object:
        if isinstance(value, list):
            return [ExpenseBatchItemInput.model_validate(item) for item in value]
        return value


class ExpenseBatchCreated(Schema):
    ids: list[UUID]
