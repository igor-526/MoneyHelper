from uuid import UUID

from core.entities import CategoryType, Transaction
from core.protocols.repositories import CategoryByIdReaderProtocol, TransactionByIdReaderProtocol


class OperationKindService:
    def __init__(self, transactions: TransactionByIdReaderProtocol, categories: CategoryByIdReaderProtocol) -> None:
        self._transactions = transactions
        self._categories = categories

    async def get_of_type(self, transaction_id: UUID, workspace_id: UUID, type: CategoryType) -> Transaction | None:
        """Операция воркспейса, чья категория имеет тип `type`; пополнение и расход различаются типом категории."""
        transaction = await self._transactions.get_by_id(transaction_id, workspace_id)
        if transaction is None:
            return None
        category = await self._categories.get_by_id(transaction.category_id, workspace_id)
        return transaction if category is not None and category.type is type else None
