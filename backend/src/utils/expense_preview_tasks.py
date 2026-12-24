import asyncio
import logging
from datetime import UTC, datetime
from uuid import UUID

from celery import Celery
from celery.exceptions import SoftTimeLimitExceeded

from core.entities import ExpensePreviewJobError
from core.exceptions import ExpensePreviewTimeoutError
from core.protocols.utils import ReceiptExtractorProtocol, S3ObjectReaderProtocol
from core.schemas import ExpensePreviewJobInput, ExpensePreviewJobResult, PhotoExtraction, RecognitionImage
from depends.repositories import get_expense_preview_job_repository
from depends.services import get_receipt_preview_service
from depends.utils import get_receipt_extractor, get_s3_storage
from settings import settings
from utils.database import SessionFactory, close_database

logger = logging.getLogger(__name__)

QUEUE = "expense_preview"
TASK_NAME = "expense_preview.recognize"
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


async def recognize_preview(
    data: ExpensePreviewJobInput,
    recognizer: ReceiptExtractorProtocol,
    storage: S3ObjectReaderProtocol,
    *,
    job_id: UUID | None = None,
) -> ExpensePreviewJobResult | None:
    categories = data.context.categories if len(data.context.categories) > 1 else ()
    comment = data.request.comment
    if data.previous is not None and data.refine_comment is not None:
        async with asyncio.timeout(settings.ai_expense_timeout):
            response = await recognizer.refine(
                data.previous, remark=data.refine_comment, categories=categories, comment=comment
            )
        return get_receipt_preview_service().build(data, PhotoExtraction.model_validate(response).receipts)
    receipts = []
    for file_ref in data.files:
        if job_id is not None:
            async with SessionFactory() as session:
                if not await get_expense_preview_job_repository(session).is_running(job_id):
                    return None
        raw = await storage.get_object(file_ref.storage_key)
        image = RecognitionImage(media_type=file_ref.content_type, data=raw)
        try:
            async with asyncio.timeout(settings.ai_expense_timeout):
                response = await recognizer.extract(image, categories=categories, comment=comment)
        finally:
            del raw
            del image
        receipts.extend(PhotoExtraction.model_validate(response).receipts)
    return get_receipt_preview_service().build(data, receipts)


async def run_expense_preview(
    job_id: UUID,
    recognizer: ReceiptExtractorProtocol,
    storage: S3ObjectReaderProtocol,
) -> None:
    async with SessionFactory.begin() as session:
        data = await get_expense_preview_job_repository(session).start(job_id, datetime.now(UTC))
    if data is None:
        return

    result = None
    error = None
    try:
        result = await recognize_preview(data, recognizer, storage, job_id=job_id)
        if result is None:
            return
    except TimeoutError, ExpensePreviewTimeoutError, SoftTimeLimitExceeded:
        error = ExpensePreviewJobError.TIMEOUT
    except Exception as exc:
        error = ExpensePreviewJobError.UNAVAILABLE
        logger.warning("Сбой распознавания задания %s: %s", job_id, type(exc).__name__)

    async with SessionFactory.begin() as session:
        await get_expense_preview_job_repository(session).finish(
            job_id,
            result=result,
            error=error,
        )


async def _run_worker_task(job_id: UUID) -> None:
    try:
        await run_expense_preview(job_id, get_receipt_extractor(), get_s3_storage())
    finally:
        await close_database()


@app.task(name=TASK_NAME)
def recognize_expense_preview(job_id: str) -> None:
    asyncio.run(_run_worker_task(UUID(job_id)))
