from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from core.entities import CategoryType, Transaction, parse_operation_tags
from core.exceptions import ClientError, ConflictError, NotFoundError
from core.protocols.repositories import (
    CategoryTreeLockerProtocol,
    TransactionBatchWriterProtocol,
)

from .operation_kind_service import OperationKindService


class OperationBatchService:
    def __init__(
        self,
        transactions: TransactionBatchWriterProtocol,
        categories: CategoryTreeLockerProtocol,
        kinds: OperationKindService,
        kind: CategoryType,
    ) -> None:
        self._transactions = transactions
        self._categories = categories
        self._kinds = kinds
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
        await self._transactions.move_operations(workspace_id, ids, category_id, datetime.now(UTC))

    async def add_tags(self, workspace_id: UUID, ids: Sequence[UUID], tags: Sequence[str]) -> None:
        normalized_tags = parse_operation_tags(tags)
        if not normalized_tags:
            raise ClientError("Необходимо указать хотя бы один тег")
        operations = await self._load_validated(workspace_id, ids)
        updates: dict[UUID, tuple[str, ...]] = {}
        for operation in operations:
            merged = parse_operation_tags([*operation.tags, *normalized_tags])
            if merged != operation.tags:
                updates[operation.id] = merged
        if updates:
            await self._transactions.set_operations_tags(
                workspace_id,
                updates,
                datetime.now(UTC),
                sync_linked_topups=self._kind is CategoryType.EXPENSE,
            )

    async def _validate(self, workspace_id: UUID, ids: Sequence[UUID]) -> list[UUID]:
        return [operation.id for operation in await self._load_validated(workspace_id, ids)]

    async def _load_validated(self, workspace_id: UUID, ids: Sequence[UUID]) -> list[Transaction]:
        unique_ids = sorted(set(ids))
        await self._categories.lock_tree(workspace_id)
        await self._transactions.lock_operations(workspace_id, unique_ids)
        operations: list[Transaction] = []
        for operation_id in unique_ids:
            operation = await self._kinds.get_of_type(operation_id, workspace_id, self._kind)
            if operation is None:
                raise NotFoundError("Операция не найдена")
            if operation.linked_expense_id is not None:
                raise ConflictError("Автопополнение изменяется через связанный расход")
            operations.append(operation)
        return operations
