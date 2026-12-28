from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from core.entities import ExpensePosition


class ExpensePositionRepositoryProtocol(Protocol):
    async def list_by_transaction_ids(
        self, workspace_id: UUID, transaction_ids: Sequence[UUID]
    ) -> dict[UUID, tuple[ExpensePosition, ...]]: ...

    async def replace(
        self,
        transaction_id: UUID,
        previous: Sequence[ExpensePosition],
        positions: Sequence[ExpensePosition],
    ) -> None: ...
