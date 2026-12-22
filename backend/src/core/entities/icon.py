from pydantic import Field

from .base import Entity


class Icon(Entity):
    """Иконка Lucide из справочника допустимых иконок."""

    name: str = Field(description="Имя иконки Lucide в kebab-case")
