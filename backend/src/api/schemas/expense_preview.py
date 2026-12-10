from uuid import UUID

from pydantic import ConfigDict, Field

from core.schemas.expense_preview_job import ExpensePreviewJobRequest


class ExpensePreviewInput(ExpensePreviewJobRequest):
    model_config = ConfigDict(extra="forbid")

    file_ids: list[UUID] = Field(min_length=1, max_length=3)
