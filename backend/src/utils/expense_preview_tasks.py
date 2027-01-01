import asyncio
import json
import logging
from datetime import UTC, datetime
from typing import cast
from uuid import UUID

from celery import Celery
from celery.exceptions import SoftTimeLimitExceeded

from core.entities import ExpensePreviewJobError
from core.exceptions import ExpensePreviewTimeoutError, FiscalReceiptError, ReceiptRecognitionError
from core.protocols.utils import ReceiptLLMProtocol, S3ObjectReaderProtocol, S3PresignedGetUrlProtocol
from core.schemas import (
    ExpensePreviewFailureRecord,
    ExpensePreviewFailureTrace,
    ExpensePreviewJobInput,
    ExpensePreviewJobResult,
    ExtractedReceipt,
)
from depends.repositories import get_expense_preview_job_repository
from depends.services import get_receipt_recognition_service
from depends.utils import get_receipt_extractor, get_s3_presigner, get_s3_storage
from settings import settings
from utils.database import SessionFactory, close_database

logger = logging.getLogger(__name__)

QUEUE = "expense_preview"
TASK_NAME = "expense_preview.recognize"
RAW_RESPONSE_LIMIT = 16384
app = Celery("moneyhelper", broker=settings.celery_broker_url.get_secret_value())
app.conf.update(
    task_default_queue=QUEUE,
    task_ignore_result=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=settings.celery_task_soft_time_limit,
    task_time_limit=settings.celery_task_time_limit,
    broker_transport_options={
        "visibility_timeout": settings.celery_visibility_timeout,
        "socket_connect_timeout": 3,
        "socket_timeout": 3,
    },
)


def truncate_raw_response(value: str, limit: int = RAW_RESPONSE_LIMIT) -> str:
    encoded = value.encode("utf-8")
    if len(encoded) <= limit:
        return value
    truncated = encoded[:limit]
    while truncated:
        try:
            return truncated.decode("utf-8")
        except UnicodeDecodeError:
            truncated = truncated[:-1]
    return ""


async def recognize_preview(
    data: ExpensePreviewJobInput,
    recognizer: ReceiptLLMProtocol,
    storage: S3ObjectReaderProtocol,
) -> ExpensePreviewJobResult | None:
    return await get_receipt_recognition_service(recognizer).process(
        data, lambda: storage, presigner=lambda: cast(S3PresignedGetUrlProtocol, storage)
    )


async def run_expense_preview(
    job_id: UUID,
    recognizer: ReceiptLLMProtocol,
    storage: S3ObjectReaderProtocol | None = None,
) -> None:
    started_at = datetime.now(UTC)
    async with SessionFactory.begin() as session:
        data = await get_expense_preview_job_repository(session).start(job_id, started_at)
    if data is None:
        return

    async def save(receipts: list[ExtractedReceipt]) -> bool:
        async with SessionFactory.begin() as session:
            return await get_expense_preview_job_repository(session).save_extracted(job_id, started_at, receipts)

    async def active() -> bool:
        async with SessionFactory() as session:
            return await get_expense_preview_job_repository(session).is_running(job_id, started_at)

    stage: str | None = None
    file_number: int | None = None

    def set_stage(current: str, photo: int | None) -> None:
        nonlocal stage, file_number
        stage, file_number = current, photo

    result = None
    error = None
    failure = None
    diagnostics = ExpensePreviewFailureTrace()
    recognizer_service = get_receipt_recognition_service(recognizer)
    try:
        result = await recognizer_service.process(
            data,
            lambda: storage if storage is not None else get_s3_storage(),
            save,
            active,
            set_stage,
            diagnostics,
            lambda: cast(S3PresignedGetUrlProtocol, storage) if storage is not None else get_s3_presigner(),
        )
        if result is None:
            return
    except Exception as exc:
        metadata = None
        validation: tuple[tuple[str, str], ...] = ()
        exception_class = type(exc).__name__
        match exc:
            case ReceiptRecognitionError():
                error, reason, metadata, validation = exc.code, exc.reason, exc.metadata, exc.validation
            case FiscalReceiptError():
                error, reason = exc.code, "Фискальный этап завершился ошибкой"
            case TimeoutError() | ExpensePreviewTimeoutError() | SoftTimeLimitExceeded():
                error, reason = ExpensePreviewJobError.TIMEOUT, "Истекло время обработки"
            case _:
                error, reason = ExpensePreviewJobError.UNAVAILABLE, f"Внутренний сбой ({exception_class})"

        snapshot = recognizer_service.failure_metadata(diagnostics)
        failure = ExpensePreviewFailureRecord(
            metadata=snapshot, raw_response=truncate_raw_response(diagnostics.raw_response)
        )
        logged = {
            **snapshot.model_dump(mode="json"),
            "job_id": str(job_id),
            "stage": stage,
            "file_number": file_number,
            "exception": exception_class,
            "code": error,
            "reason": reason,
            "validation": validation,
            "finish_reason": metadata.finish_reason if metadata is not None else snapshot.finish_reason,
            "refusal": metadata.refusal if metadata is not None else snapshot.refusal,
            "completion_tokens": metadata.completion_tokens if metadata is not None else snapshot.completion_tokens,
        }
        logger.warning("Сбой распознавания: %s", json.dumps(logged, ensure_ascii=False))

    diagnostics_failed = False
    async with SessionFactory.begin() as session:
        diagnostics_failed = await get_expense_preview_job_repository(session).finish(
            job_id,
            result=result,
            error=error,
            started_at=started_at,
            failure=failure,
        )
    if diagnostics_failed is True:
        logger.warning("Не удалось сохранить диагностику сбоя: job_id=%s", job_id)


async def _run_worker_task(job_id: UUID) -> None:
    try:
        await run_expense_preview(job_id, get_receipt_extractor())
    finally:
        await close_database()


@app.task(name=TASK_NAME)
def recognize_expense_preview(job_id: str) -> None:
    asyncio.run(_run_worker_task(UUID(job_id)))
