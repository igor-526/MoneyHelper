from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class Entity(BaseModel):
    """Базовая доменная сущность с UUID-идентификатором."""

    id: UUID = Field(default_factory=uuid4, description="Идентификатор сущности")


class TimestampMixin(BaseModel):
    """Примесь с моментами создания и последнего изменения сущности."""

    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), description="Момент создания (UTC)")
    updated_at: datetime | None = Field(default=None, description="Момент последнего изменения (UTC)")
