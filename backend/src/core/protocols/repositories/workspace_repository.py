from datetime import datetime
from typing import Protocol
from uuid import UUID

from core.entities import Workspace
from core.protocols.repositories.workspace_currency_reader import WorkspaceCurrencyReader


class WorkspaceRepository(WorkspaceCurrencyReader, Protocol):
    async def add(self, workspace: Workspace) -> Workspace: ...

    async def get_by_id(self, workspace_id: UUID, user_id: UUID, *, for_update: bool = False) -> Workspace | None: ...

    async def list(self, user_id: UUID, *, limit: int, offset: int) -> list[Workspace]: ...

    async def count(self, user_id: UUID) -> int: ...

    async def update(
        self, workspace_id: UUID, user_id: UUID, *, name: str, currency_id: UUID, now: datetime
    ) -> Workspace | None: ...

    async def delete(self, workspace_id: UUID, user_id: UUID) -> bool: ...
