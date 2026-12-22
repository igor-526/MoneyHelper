from collections.abc import Sequence

from pydantic import ConfigDict, Field, field_validator

from core.entities import normalize_tags

from ..baseschema import BaseSchema


class TagFilter(BaseSchema):
    """Фильтр операций по тегам."""

    model_config = ConfigDict(frozen=True)

    tags: tuple[str, ...] | None = Field(default=None, description="Теги, хотя бы один из которых есть у операции")
    untagged: bool = Field(default=False, description="Включать операции без тегов")

    @field_validator("tags")
    @classmethod
    def normalize(cls, value: tuple[str, ...] | None) -> tuple[str, ...] | None:
        return normalize_tags(value, max_count=None) if value is not None else None

    @classmethod
    def from_query(cls, tags: list[str] | None, untagged: bool) -> TagFilter | None:
        tag_filter = cls(tags=tuple(tags) if tags is not None else None, untagged=untagged)
        return tag_filter if tag_filter.is_active else None

    @property
    def is_active(self) -> bool:
        return self.tags is not None or self.untagged

    @property
    def is_empty_match(self) -> bool:
        return self.tags == () and not self.untagged

    def matches(self, operation_tags: Sequence[str]) -> bool:
        if not self.is_active:
            return True
        if self.is_empty_match:
            return False
        if self.untagged and not operation_tags:
            return True
        if self.tags:
            return bool(set(self.tags).intersection(operation_tags))
        return False
