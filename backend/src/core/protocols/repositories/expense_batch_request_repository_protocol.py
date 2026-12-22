from typing import Protocol
from uuid import UUID


class ExpenseBatchRequestRepositoryProtocol(Protocol):
    async def claim(self, workspace_id: UUID, key: UUID, fingerprint: str) -> tuple[str, list[UUID] | None]: ...

    async def complete(self, workspace_id: UUID, key: UUID, ids: list[UUID]) -> None: ...
