from pydantic import ConfigDict, Field

from core.schemas.expense_preview_job import ExpensePreviewJobRequest


class ExpensePreviewInput(ExpensePreviewJobRequest):
    model_config = ConfigDict(extra="forbid")

    images: list[str] = Field(min_length=1, max_length=3)
