from uuid import UUID

from pydantic import Field, field_validator

from core.entities import normalize_tags

from ..baseschema import BaseSchema


class OperationBatchDelete(BaseSchema):
    """Запрос на массовое удаление операций."""

    ids: list[UUID] = Field(min_length=1, max_length=100, description="Идентификаторы операций, от 1 до 100")


class OperationBatchMove(OperationBatchDelete):
    """Запрос на массовый перенос операций в другую категорию."""

    category_id: UUID = Field(description="Идентификатор целевой категории")


class OperationBatchTags(OperationBatchDelete):
    """Запрос на массовое добавление тегов к операциям."""

    tags: list[str] = Field(
        min_length=1, description="Добавляемые теги: нижний регистр, без пробелов, # и запятых, до 50 символов"
    )

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        return list(normalize_tags(value))
