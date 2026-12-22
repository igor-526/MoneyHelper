from pydantic import ConfigDict, Field

from core.entities import CategoryType

from ..baseschema import BaseSchema


class TagListParams(BaseSchema):
    """Параметры запроса списка тегов воркспейса."""

    model_config = ConfigDict(extra="forbid")

    type: CategoryType | None = Field(
        default=None, description="Тип операций, теги которых нужны; без значения — теги всех операций"
    )


class TagsOut(BaseSchema):
    """Список тегов, использованных в операциях воркспейса."""

    items: list[str] = Field(description="Нормализованные теги")
