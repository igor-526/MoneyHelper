from collections.abc import Sequence
from uuid import UUID

from core.entities import CategoryType
from core.exceptions import ClientError
from core.protocols import TagReader
from core.schemas.tags import normalize_tags


def parse_operation_tags(raw: Sequence[str]) -> tuple[str, ...]:
    try:
        return normalize_tags(raw)
    except ValueError as exc:
        raise ClientError(str(exc)) from exc


class TagService:
    def __init__(self, tags: TagReader) -> None:
        self._tags = tags

    async def list_tags(self, workspace_id: UUID, *, type: CategoryType | None = None) -> list[str]:
        return await self._tags.list_tags(workspace_id, type=type)
