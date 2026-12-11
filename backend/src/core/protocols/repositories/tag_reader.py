from typing import Protocol
from uuid import UUID

from core.entities import CategoryType


class TagReader(Protocol):
    async def list_tags(self, workspace_id: UUID, *, type: CategoryType | None = None) -> list[str]: ...
