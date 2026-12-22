from uuid import UUID

from pydantic import Field

from .base import Entity, TimestampMixin


class Workspace(Entity, TimestampMixin):
    """Воркспейс пользователя с основной валютой учёта."""

    user_id: UUID = Field(description="Идентификатор пользователя-владельца")
    name: str = Field(description="Название воркспейса")
    currency_id: UUID = Field(description="Идентификатор основной валюты воркспейса")
