from enum import StrEnum
from uuid import UUID

from pydantic import Field

from .base import Entity, TimestampMixin


class CategoryType(StrEnum):
    """Тип категории: доход или расход."""

    INCOME = "income"
    EXPENSE = "expense"


class Category(Entity, TimestampMixin):
    """Категория доходов или расходов воркспейса."""

    workspace_id: UUID = Field(description="Идентификатор воркспейса-владельца")
    type: CategoryType = Field(description="Тип категории: доход или расход")
    name: str = Field(description="Название категории")
    icon: str = Field(description="Имя иконки Lucide в kebab-case")
    parent_id: UUID | None = Field(default=None, description="Идентификатор родительской категории")
    ai_description: str | None = Field(default=None, description="Расширенное описание категории для ИИ-распознавания")
