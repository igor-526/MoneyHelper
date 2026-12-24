from datetime import datetime
from uuid import UUID

from pydantic import Field, field_validator

from core.entities import CategoryType

from ..baseschema import BaseSchema
from .pagination import PageParams


class CategoryCreate(BaseSchema):
    """Данные для создания или изменения категории."""

    type: CategoryType = Field(description="Тип категории: доход или расход")
    name: str = Field(min_length=1, max_length=100, description="Название категории")
    icon: str = Field(description="Имя иконки Lucide в kebab-case из справочника иконок")
    parent_id: UUID | None = Field(
        default=None, description="Идентификатор родительской категории; без значения — категория верхнего уровня"
    )

    ai_description: str | None = Field(
        default=None,
        max_length=500,
        description="Расширенное описание категории для ИИ-распознавания чеков; пустое значение сохраняется как null",
    )

    @field_validator("ai_description")
    @classmethod
    def strip_ai_description(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name не может быть пустым")
        return stripped


CategoryUpdate = CategoryCreate


class CategoryListParams(PageParams):
    """`PageParams` с добавленным фильтром по типу.

    FastAPI разворачивает Pydantic-модель в отдельные query-параметры только когда она — единственный
    query-параметр обработчика (см. `fastapi.dependencies.utils._get_flat_fields_from_params`). Отдельный
    `type: CategoryType | None` рядом с `Annotated[PageParams, Query()]` в сигнатуре эндпоинта ломает это
    разворачивание, поэтому фильтр включён в саму модель пагинации.
    """

    type: CategoryType | None = Field(default=None, description="Тип категорий; без значения — все типы")


class CategoryOut(BaseSchema):
    """Категория операций воркспейса."""

    id: UUID = Field(description="Идентификатор категории")
    type: CategoryType = Field(description="Тип категории: доход или расход")
    name: str = Field(description="Название категории")
    icon: str = Field(description="Имя иконки Lucide в kebab-case")
    parent_id: UUID | None = Field(description="Идентификатор родительской категории; null — верхний уровень")
    ai_description: str | None = Field(description="Расширенное описание категории для ИИ; null, если не задано")
    created_at: datetime = Field(description="Момент создания в UTC")
    updated_at: datetime | None = Field(description="Момент последнего изменения в UTC; null, если не изменялся")
