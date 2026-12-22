from uuid import UUID

from core.entities import CategoryType
from core.protocols.repositories import TagReaderProtocol


class TagService:
    def __init__(self, tags: TagReaderProtocol) -> None:
        self._tags = tags

    async def list_tags(self, workspace_id: UUID, *, type: CategoryType | None = None) -> list[str]:
        return await self._tags.list_tags(workspace_id, type=type)
