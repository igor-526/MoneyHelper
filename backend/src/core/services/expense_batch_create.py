import hashlib
from uuid import UUID

from core.exceptions import ClientError, ConflictError, NotFoundError
from core.protocols.expense_batch_request import ExpenseBatchRequestRepository
from core.protocols.repositories.workspace_repository import WorkspaceRepository
from core.schemas.expense_batch_create import ExpenseBatchCreate
from core.services.transaction import TransactionService


class ExpenseBatchService:
    def __init__(
        self,
        workspaces: WorkspaceRepository,
        requests: ExpenseBatchRequestRepository,
        transactions: TransactionService,
    ) -> None:
        self._workspaces = workspaces
        self._requests = requests
        self._transactions = transactions

    async def create(self, workspace_id: UUID, user_id: UUID, key: UUID, body: ExpenseBatchCreate) -> list[UUID]:
        if await self._workspaces.get_by_id(workspace_id, user_id) is None:
            raise NotFoundError("Воркспейс не найден")
        if len({item.category_id for item in body.items}) != len(body.items):
            raise ClientError("В пачке допустима только одна операция на категорию")
        fingerprint = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
        recorded, ids = await self._requests.claim(workspace_id, key, fingerprint)
        if recorded != fingerprint:
            raise ConflictError("Этот ключ уже использован для другой пачки расходов")
        if ids is not None:
            return ids

        ids = []
        for item in body.items:
            transaction = await self._transactions.create_transaction(
                workspace_id,
                wallet_id=body.wallet_id,
                category_id=item.category_id,
                amount=item.amount,
                auto_topup_amount=item.auto_topup_amount,
                occurred_at=body.occurred_at,
                comment=item.comment,
            )
            ids.append(transaction.id)
        await self._requests.complete(workspace_id, key, ids)
        return ids
