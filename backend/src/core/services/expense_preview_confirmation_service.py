import hashlib
from datetime import UTC, datetime, time
from decimal import Decimal
from uuid import UUID

from core.exceptions import ClientError, ConflictError, NotFoundError
from core.protocols.repositories import ExpensePreviewConfirmationRepositoryProtocol
from core.schemas.api import ExpensePreviewConfirm, ExpensePreviewOut

from .transaction_service import TransactionService


class ExpensePreviewConfirmationService:
    def __init__(self, jobs: ExpensePreviewConfirmationRepositoryProtocol, expenses: TransactionService) -> None:
        self._jobs = jobs
        self._expenses = expenses

    async def confirm(
        self, workspace_id: UUID, user_id: UUID, job_id: UUID, key: UUID, body: ExpensePreviewConfirm
    ) -> list[UUID]:
        digest = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
        result, stored_key, stored_digest, ids = await self._jobs.lock_confirmation(workspace_id, user_id, job_id)
        if ids is not None:
            if stored_key == key and stored_digest == digest:
                return ids
            raise ConflictError("Задание уже подтверждено")
        if result is None:
            raise ConflictError("Задание ещё не готово к подтверждению")
        self._validate(result, body)
        has_auto_topup = result.auto_topup_amount is not None
        wallet = await self._jobs.lock_wallet_settings(workspace_id, result.wallet_id, lock_workspace=has_auto_topup)
        if wallet is None:
            raise NotFoundError("Кошелёк не найден")
        if wallet.currency != result.currency:
            raise ConflictError("Валюта кошелька изменилась. Запустите распознавание заново")
        if has_auto_topup:
            expected = (result.auto_topup_category_id, result.auto_topup_currency)
            actual = (wallet.auto_topup_category_id, wallet.workspace_currency)
            if None in expected or actual != expected or wallet.workspace_currency == wallet.currency:
                raise ConflictError("Настройки автопополнения изменились. Запустите распознавание заново")
        job_file_ids = await self._jobs.list_file_ids(job_id)
        created = []
        for block in body.blocks:
            occurred_at = datetime.combine(block.occurred_at, time.min)
            for item in block.items:
                expense = await self._expenses.create_transaction(
                    workspace_id,
                    wallet_id=result.wallet_id,
                    category_id=item.category_id,
                    amount=item.amount,
                    occurred_at=occurred_at,
                    comment=(item.comment or "").strip() or None,
                    auto_topup_amount=item.auto_topup_amount,
                    file_ids=job_file_ids,
                    positions=item.positions,
                )
                created.append(expense.id)
        await self._jobs.mark_confirmed(job_id, key, digest, created, datetime.now(UTC))
        return created

    @staticmethod
    def _validate(result: ExpensePreviewOut, body: ExpensePreviewConfirm) -> None:
        actual_ids = {block.id for block in body.blocks}
        if len(actual_ids) != len(body.blocks) or actual_ids != {block.id for block in result.blocks}:
            raise ClientError("При подтверждении нужны все блоки предпросмотра")
        total = sum(block.wallet_amount for block in body.blocks)
        if result.wallet_amount is not None and total != result.wallet_amount:
            raise ClientError("Итог по блокам не совпадает с суммой списания")
        topup_total = sum(item.auto_topup_amount or Decimal(0) for block in body.blocks for item in block.items)
        if topup_total != (result.auto_topup_amount or Decimal(0)):
            raise ClientError("Итог эквивалентов не совпадает с введённой суммой в основной валюте")
        for block in body.blocks:
            if len({item.category_id for item in block.items}) != len(block.items):
                raise ClientError("В блоке допустима только одна операция на категорию")
            if sum(item.amount for item in block.items) != block.wallet_amount:
                raise ClientError("Итог по операциям не совпадает с суммой блока")
