import hashlib
from collections.abc import Sequence
from datetime import datetime, time
from decimal import Decimal
from uuid import UUID

from core.entities.file import AI_PREVIEW_IMAGE_CONTENT_TYPES
from core.exceptions import ClientError, ConflictError, ExpensePreviewTooLargeError, NotFoundError
from core.protocols.clock import Clock
from core.protocols.expense_preview_job import (
    ExpensePreviewConfirmationRepository,
    ExpensePreviewJobRepository,
    ExpenseWriter,
)
from core.protocols.file import FileLookup
from core.protocols.id_generator import IdGenerator
from core.schemas.expense_preview_job import (
    ExpensePreviewConfirm,
    ExpensePreviewJobFile,
    ExpensePreviewJobInput,
    ExpensePreviewJobRequest,
    ExpensePreviewJobState,
    ExpensePreviewOut,
)


def fingerprint(request: ExpensePreviewJobRequest, file_ids: Sequence[UUID]) -> str:
    digest = hashlib.sha256(request.model_dump_json().encode())
    for file_id in file_ids:
        digest.update(file_id.bytes)
    return digest.hexdigest()


async def validate_preview_files(
    files_reader: FileLookup,
    workspace_id: UUID,
    file_ids: Sequence[UUID],
    *,
    max_image_bytes: int,
    max_image_pixels: int,
) -> tuple[ExpensePreviewJobFile, ...]:
    if len(set(file_ids)) != len(file_ids):
        raise ClientError("Файлы не должны повторяться")
    found = await files_reader.get_by_ids(workspace_id, file_ids)
    by_id = {stored.id: stored for stored in found}
    if len(by_id) != len(file_ids):
        raise NotFoundError("Файл не найден")

    job_files: list[ExpensePreviewJobFile] = []
    for file_id in file_ids:
        stored = by_id[file_id]
        if stored.content_type not in AI_PREVIEW_IMAGE_CONTENT_TYPES:
            raise ClientError("Загрузите корректное изображение JPEG, PNG или WebP")
        if stored.image_width is None or stored.image_height is None:
            raise ClientError("Загрузите корректное изображение JPEG, PNG или WebP")
        if stored.is_animated is True:
            raise ClientError("Загрузите статичное изображение")
        if stored.size_bytes > max_image_bytes:
            raise ExpensePreviewTooLargeError("Превышен размер изображения")
        if stored.image_width * stored.image_height > max_image_pixels:
            raise ExpensePreviewTooLargeError("Превышено разрешение изображения")
        job_files.append(
            ExpensePreviewJobFile(
                file_id=stored.id,
                storage_key=stored.storage_key,
                content_type=stored.content_type,
            )
        )
    return tuple(job_files)


class ExpensePreviewJobService:
    def __init__(self, jobs: ExpensePreviewJobRepository, clock: Clock, ids: IdGenerator) -> None:
        self._jobs = jobs
        self._clock = clock
        self._ids = ids

    async def find_existing(self, workspace_id: UUID, user_id: UUID, key: UUID, fingerprint: str) -> UUID | None:
        return await self._jobs.find_existing(workspace_id, user_id, key, fingerprint)

    async def enqueue(
        self, workspace_id: UUID, user_id: UUID, key: UUID, fingerprint: str, data: ExpensePreviewJobInput
    ) -> UUID:
        payment = data.request.wallet_amount
        if payment is not None and payment != payment.quantize(
            Decimal(1).scaleb(-data.context.currency.decimal_places)
        ):
            raise ClientError("Сумма списания не соответствует точности валюты кошелька")
        auto_topup = data.request.auto_topup_amount
        if auto_topup is not None:
            if payment is None:
                raise ClientError("Для эквивалента укажите сумму списания в валюте кошелька")
            currency = data.context.auto_topup_currency
            if currency is None or data.context.auto_topup_category_id is None:
                raise ClientError("У кошелька не настроено автопополнение")
            if auto_topup != auto_topup.quantize(Decimal(1).scaleb(-currency.decimal_places)):
                raise ClientError("Эквивалент не соответствует точности основной валюты")
        now = self._clock.now()
        return await self._jobs.enqueue(
            job_id=self._ids.new(),
            workspace_id=workspace_id,
            user_id=user_id,
            key=key,
            fingerprint=fingerprint,
            data=data,
            now=now,
        )

    async def read_state(self, workspace_id: UUID, user_id: UUID, job_id: UUID) -> ExpensePreviewJobState:
        return await self._jobs.read_state(workspace_id, user_id, job_id)

    async def read_result(self, workspace_id: UUID, user_id: UUID, job_id: UUID) -> ExpensePreviewOut:
        return await self._jobs.read_result(workspace_id, user_id, job_id)

    async def list_jobs(
        self, workspace_id: UUID, user_id: UUID, limit: int, offset: int
    ) -> tuple[list[ExpensePreviewJobState], int]:
        return await self._jobs.list_jobs(workspace_id, user_id, limit, offset)

    async def remove(self, workspace_id: UUID, user_id: UUID, job_id: UUID) -> None:
        await self._jobs.remove(workspace_id, user_id, job_id)


class ExpensePreviewConfirmationService:
    def __init__(self, jobs: ExpensePreviewConfirmationRepository, expenses: ExpenseWriter, clock: Clock) -> None:
        self._jobs = jobs
        self._expenses = expenses
        self._clock = clock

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
                )
                created.append(expense.id)
        await self._jobs.mark_confirmed(job_id, key, digest, created, self._clock.now())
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
