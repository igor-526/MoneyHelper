from uuid import UUID

from pydantic import Field

from core.schemas.base import Schema


class OperationBatchDelete(Schema):
    ids: list[UUID] = Field(min_length=1, max_length=100)


class OperationBatchMove(OperationBatchDelete):
    category_id: UUID
