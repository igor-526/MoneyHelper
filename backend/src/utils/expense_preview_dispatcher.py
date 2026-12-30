import asyncio
import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from core.entities import ExpensePreviewJobError
from depends.repositories import get_expense_preview_job_repository
from settings import settings
from utils.database import SessionFactory, close_database
from utils.expense_preview_tasks import QUEUE, TASK_NAME, app

logger = logging.getLogger(__name__)


def _publish(job_id: UUID) -> None:
    app.send_task(TASK_NAME, args=[str(job_id)], queue=QUEUE, retry=False)


async def dispatch_once() -> None:
    now = datetime.now(UTC)
    token = uuid4()
    async with SessionFactory.begin() as session:
        repository = get_expense_preview_job_repository(session)
        await repository.purge_stale_failures(now)
        interrupted = await repository.recover(
            now - timedelta(seconds=settings.celery_task_time_limit + 30),
            now - timedelta(seconds=settings.ai_expense_queue_ttl_seconds),
        )
        diagnostics_failed = repository.diagnostics_write_failed
        due = await repository.lease_publications(now, now + timedelta(seconds=30), token, 10)

    if diagnostics_failed:
        logger.warning("Не удалось сохранить диагностику сбоя при восстановлении заданий")

    for job_id in interrupted:
        logger.warning(
            "Обработка задания прервана: job_id=%s code=%s stage=null file_number=null",
            job_id,
            ExpensePreviewJobError.INTERRUPTED,
        )

    for job_id in due:
        try:
            await asyncio.to_thread(_publish, job_id)
        except Exception as exc:
            logger.warning("Сбой публикации задания %s: %s", job_id, type(exc).__name__)
            delay = settings.ai_expense_publish_retry_seconds
        else:
            delay = settings.ai_expense_republish_seconds
        async with SessionFactory.begin() as session:
            await get_expense_preview_job_repository(session).reschedule(
                job_id, token, datetime.now(UTC) + timedelta(seconds=delay)
            )


async def dispatch_forever() -> None:
    try:
        while True:
            try:
                await dispatch_once()
            except Exception as exc:
                logger.error("Сбой обслуживания очереди распознавания: %s", type(exc).__name__)
            await asyncio.sleep(settings.ai_expense_dispatch_interval)
    finally:
        await close_database()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(dispatch_forever())
