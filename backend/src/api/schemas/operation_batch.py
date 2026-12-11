from uuid import UUID

from pydantic import Field, field_validator

from core.schemas.base import Schema
from core.schemas.tags import normalize_tags


class OperationBatchDelete(Schema):
    ids: list[UUID] = Field(min_length=1, max_length=100)


class OperationBatchMove(OperationBatchDelete):
    category_id: UUID


class OperationBatchTags(OperationBatchDelete):
    tags: list[str] = Field(min_length=1)

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        return list(normalize_tags(value))
