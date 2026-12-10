import asyncio
import logging
from uuid import UUID

from celery import Celery
from celery.exceptions import SoftTimeLimitExceeded

from core.exceptions.expense_preview import ExpensePreviewTimeoutError
from core.protocols.expense_recognizer import RecognitionImage
from core.protocols.file import ObjectStorage
from core.protocols.receipt_extractor import ReceiptExtractor
from core.schemas.expense_preview_job import ExpensePreviewJobError, ExpensePreviewJobInput, ExpensePreviewOut
from core.schemas.receipt_extraction import PhotoExtraction
from core.services.receipt_extraction import build_receipt_preview
from depends.expense_preview import get_expense_recognizer
from depends.file import get_object_storage
from depends.providers import get_clock
from repositories.expense_preview_job import ExpensePreviewJobRepository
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
    recognizer: ReceiptExtractor,
    storage: ObjectStorage,
    *,
    job_id: UUID | None = None,
) -> ExpensePreviewOut | None:
    categories = data.context.categories if len(data.context.categories) > 1 else ()
    receipts = []
    for file_ref in data.files:
        if job_id is not None:
            async with SessionFactory() as session:
                if not await ExpensePreviewJobRepository(session).is_running(job_id):
                    return None
        raw = await storage.get_object(file_ref.storage_key)
        image = RecognitionImage(file_ref.content_type, raw)
        try:
            async with asyncio.timeout(settings.ai_expense_timeout):
                response = await recognizer.extract(image, categories=categories)
        finally:
            del raw
            del image
        receipts.extend(PhotoExtraction.model_validate(response).receipts)
    return build_receipt_preview(data, receipts)


async def run_expense_preview(
    job_id: UUID,
    recognizer: ReceiptExtractor,
    storage: ObjectStorage,
) -> None:
    clock = get_clock()
    async with SessionFactory.begin() as session:
        data = await ExpensePreviewJobRepository(session).start(job_id, clock.now())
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
        await ExpensePreviewJobRepository(session).finish(
            job_id,
            result=result,
            error=error,
        )


async def _run_worker_task(job_id: UUID) -> None:
    try:
        await run_expense_preview(job_id, get_expense_recognizer(), get_object_storage())
    finally:
        await close_database()


@app.task(name=TASK_NAME)
def recognize_expense_preview(job_id: str) -> None:
    asyncio.run(_run_worker_task(UUID(job_id)))
