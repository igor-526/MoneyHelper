import hashlib
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from core.entities import AI_PREVIEW_IMAGE_CONTENT_TYPES
from core.exceptions import ClientError, ExpensePreviewTooLargeError, NotFoundError
from core.protocols.repositories import ExpensePreviewJobRepositoryProtocol, FileLookupProtocol
from core.schemas import ExpensePreviewJobFile, ExpensePreviewJobInput
from core.schemas.api import ExpensePreviewJobRequest, ExpensePreviewJobState, ExpensePreviewOut


class ExpensePreviewJobService:
    def __init__(self, jobs: ExpensePreviewJobRepositoryProtocol, files: FileLookupProtocol) -> None:
        self._jobs = jobs
        self._files = files

    @staticmethod
    def fingerprint(request: ExpensePreviewJobRequest, file_ids: Sequence[UUID]) -> str:
        digest = hashlib.sha256(request.model_dump_json().encode())
        for file_id in file_ids:
            digest.update(file_id.bytes)
        return digest.hexdigest()

    async def validate_files(
        self,
        workspace_id: UUID,
        file_ids: Sequence[UUID],
        *,
        max_image_bytes: int,
        max_image_pixels: int,
    ) -> tuple[ExpensePreviewJobFile, ...]:
        if len(set(file_ids)) != len(file_ids):
            raise ClientError("Файлы не должны повторяться")
        found = await self._files.get_by_ids(workspace_id, file_ids)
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
        now = datetime.now(UTC)
        return await self._jobs.enqueue(
            job_id=uuid4(),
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

    async def refine(
        self,
        workspace_id: UUID,
        user_id: UUID,
        job_id: UUID,
        comment: str,
        *,
        photo_enabled: bool = True,
        llm_enabled: bool = True,
    ) -> None:
        state = await self._jobs.read_state(workspace_id, user_id, job_id)
        if not (llm_enabled if state.job_type == "qr" else photo_enabled):
            raise NotFoundError("Доработка расходов отключена")
        await self._jobs.begin_refine(workspace_id, user_id, job_id, comment, datetime.now(UTC))

    async def retry(
        self, workspace_id: UUID, user_id: UUID, job_id: UUID, *, qr_enabled: bool, llm_enabled: bool
    ) -> None:
        await self._jobs.retry(
            workspace_id, user_id, job_id, datetime.now(UTC), qr_enabled=qr_enabled, llm_enabled=llm_enabled
        )

    async def remove(self, workspace_id: UUID, user_id: UUID, job_id: UUID) -> None:
        await self._jobs.remove(workspace_id, user_id, job_id)
