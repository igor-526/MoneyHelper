import asyncio
import logging
from datetime import UTC, datetime
from uuid import UUID

from celery import Celery
from celery.exceptions import SoftTimeLimitExceeded

from core.entities import ExpensePreviewJobError
from core.exceptions import ExpensePreviewTimeoutError, FiscalReceiptError
from core.protocols.utils import ReceiptLLMProtocol, S3ObjectReaderProtocol
from core.schemas import ExpensePreviewJobInput, ExpensePreviewJobResult, ExtractedReceipt
from depends.repositories import get_expense_preview_job_repository
from depends.services import get_receipt_recognition_service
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
    recognizer: ReceiptLLMProtocol,
    storage: S3ObjectReaderProtocol,
) -> ExpensePreviewJobResult | None:
    return await get_receipt_recognition_service(recognizer).process(data, lambda: storage)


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

    result = None
    error = None
    try:
        result = await get_receipt_recognition_service(recognizer).process(
            data,
            lambda: storage if storage is not None else get_s3_storage(),
            save,
            active,
        )
        if result is None:
            return
    except TimeoutError, ExpensePreviewTimeoutError, SoftTimeLimitExceeded:
        error = ExpensePreviewJobError.TIMEOUT
    except FiscalReceiptError as exc:
        error = exc.code
    except Exception as exc:
        error = ExpensePreviewJobError.UNAVAILABLE
        logger.warning("Сбой распознавания задания %s: %s", job_id, type(exc).__name__)

    async with SessionFactory.begin() as session:
        await get_expense_preview_job_repository(session).finish(
            job_id,
            result=result,
            error=error,
            started_at=started_at,
        )


async def _run_worker_task(job_id: UUID) -> None:
    try:
        await run_expense_preview(job_id, get_receipt_extractor())
    finally:
        await close_database()


@app.task(name=TASK_NAME)
def recognize_expense_preview(job_id: str) -> None:
    asyncio.run(_run_worker_task(UUID(job_id)))
