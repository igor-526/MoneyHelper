from datetime import datetime
from uuid import UUID

from pydantic import Field, field_validator

from ..baseschema import BaseSchema


class WorkspaceName(BaseSchema):
    """Название воркспейса с обрезкой пробелов по краям."""

    name: str = Field(min_length=1, max_length=100, description="Название воркспейса")

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name не может быть пустым")
        return stripped


class WorkspaceCreate(WorkspaceName):
    """Данные для создания воркспейса."""

    currency_id: UUID = Field(description="Идентификатор основной валюты воркспейса")


class WorkspaceUpdate(WorkspaceName):
    """Данные для изменения воркспейса."""

    currency_id: UUID | None = Field(
        default=None, description="Новая основная валюта воркспейса; без значения — валюта не меняется"
    )


class WorkspaceOut(BaseSchema):
    """Воркспейс пользователя."""

    id: UUID = Field(description="Идентификатор воркспейса")
    name: str = Field(description="Название воркспейса")
    currency_id: UUID = Field(description="Идентификатор основной валюты воркспейса")
    created_at: datetime = Field(description="Момент создания в UTC")
    updated_at: datetime | None = Field(description="Момент последнего изменения в UTC; null, если не изменялся")
