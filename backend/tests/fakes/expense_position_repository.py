from collections.abc import Sequence
from uuid import UUID

from core.entities import ExpensePosition
from core.protocols.repositories import TransactionByIdReaderProtocol


class InMemoryExpensePositionRepository:
    def __init__(self, transactions: TransactionByIdReaderProtocol) -> None:
        self._transactions = transactions
        self._positions: dict[UUID, tuple[ExpensePosition, ...]] = {}

    async def list_by_transaction_ids(
        self, workspace_id: UUID, transaction_ids: Sequence[UUID]
    ) -> dict[UUID, tuple[ExpensePosition, ...]]:
        result = {}
        for transaction_id in transaction_ids:
            if transaction_id not in self._positions:
                continue
            if await self._transactions.get_by_id(transaction_id, workspace_id) is not None:
                result[transaction_id] = self._positions[transaction_id]
        return result

    async def replace(
        self,
        transaction_id: UUID,
        previous: Sequence[ExpensePosition],
        positions: Sequence[ExpensePosition],
    ) -> None:
        self._positions[transaction_id] = tuple(positions)
