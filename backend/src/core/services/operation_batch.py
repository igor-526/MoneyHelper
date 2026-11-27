from collections.abc import Sequence
from uuid import UUID

from core.entities import CategoryType
from core.exceptions import ClientError, ConflictError, NotFoundError
from core.protocols import CategoryRepository, Clock, TransactionRepository
from core.services.transaction_kind import get_of_type


class OperationBatch:
    def __init__(
        self, transactions: TransactionRepository, categories: CategoryRepository, clock: Clock, kind: CategoryType
    ) -> None:
        self._transactions = transactions
        self._categories = categories
        self._clock = clock
        self._kind = kind

    async def delete(self, workspace_id: UUID, ids: Sequence[UUID]) -> None:
        ids = await self._validate(workspace_id, ids)
        for operation_id in ids:
            await self._transactions.delete(operation_id, workspace_id)

    async def move(self, workspace_id: UUID, ids: Sequence[UUID], category_id: UUID) -> None:
        ids = await self._validate(workspace_id, ids)
        category = await self._categories.get_by_id(category_id, workspace_id)
        if category is None:
            raise NotFoundError("Категория не найдена")
        if category.type is not self._kind:
            raise ClientError("Категория должна быть того же типа, что и операции")
        await self._transactions.move_operations(workspace_id, ids, category_id, self._clock.now())

    async def _validate(self, workspace_id: UUID, ids: Sequence[UUID]) -> list[UUID]:
        unique_ids = sorted(set(ids))
        await self._categories.lock_tree(workspace_id)
        await self._transactions.lock_operations(workspace_id, unique_ids)
        for operation_id in unique_ids:
            operation = await get_of_type(self._transactions, self._categories, operation_id, workspace_id, self._kind)
            if operation is None:
                raise NotFoundError("Операция не найдена")
            if operation.linked_expense_id is not None:
                raise ConflictError("Автопополнение изменяется через связанный расход")
        return unique_ids
