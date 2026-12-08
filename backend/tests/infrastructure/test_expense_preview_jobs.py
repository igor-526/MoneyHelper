import asyncio
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from multiprocessing import get_context
from uuid import UUID, uuid4

import pytest
from celery.contrib.testing.worker import start_worker
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from core.exceptions import ConflictError, NotFoundError
from core.protocols.expense_recognizer import RecognitionCategory, RecognitionImage
from core.schemas.expense_preview_job import (
    ExpensePreviewJobError,
    ExpensePreviewJobInput,
    ExpensePreviewJobRequest,
    ExpensePreviewJobStatus,
)
from core.schemas.receipt_extraction import PhotoExtraction
from core.services.expense_preview import ExpensePreviewContext
from models import currencies, expense_preview_job_inputs, expense_preview_outbox, users
from repositories.expense_preview_job import ExpensePreviewJobRepository
from settings import settings
from tests.fakes.receipt_extractor import MockReceiptExtractor
from tests.infrastructure.test_expense_service import Environment
from utils import expense_preview_dispatcher, expense_preview_tasks


def _input(env: Environment) -> ExpensePreviewJobInput:
    return ExpensePreviewJobInput(
        request=ExpensePreviewJobRequest(
            wallet_id=env.cny_wallet.id,
            category_ids=[],
            wallet_amount=Decimal(10),
        ),
        context=ExpensePreviewContext(
            env.cny.model_copy(update={"code": "CNY"}), None, (RecognitionCategory(env.expense.id, env.expense.name),)
        ),
        images=(RecognitionImage("image/png", b"fake"),),
    )


async def _enqueue(env: Environment, key: UUID, now: datetime, fingerprint: str = "same") -> UUID:
    return await ExpensePreviewJobRepository(env.session).enqueue(
        job_id=uuid4(),
        workspace_id=env.workspace.id,
        user_id=env.user.id,
        key=key,
        fingerprint=fingerprint,
        data=_input(env),
        now=now,
    )


async def _cleanup(sessions: async_sessionmaker[AsyncSession], env: Environment) -> None:
    async with sessions.begin() as session:
        await session.execute(delete(users).where(users.c.id == env.user.id))
        await session.execute(delete(currencies).where(currencies.c.id.in_([env.cny.id, env.rub.id])))


async def test_enqueue_is_atomic_and_concurrently_idempotent(engine: AsyncEngine) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
    now, key = datetime.now(UTC), uuid4()

    async def enqueue() -> UUID:
        async with sessions.begin() as session:
            env.session = session
            return await _enqueue(env, key, now)

    try:
        first, second = await asyncio.wait_for(asyncio.gather(enqueue(), enqueue()), timeout=10)
        assert first == second
        async with sessions.begin() as session:
            env.session = session
            repository = ExpensePreviewJobRepository(session)
            publications = await session.scalar(
                select(func.count())
                .select_from(expense_preview_outbox)
                .where(expense_preview_outbox.c.job_id == first)
            )
            assert publications == 1
            assert (await repository.read_state(env.workspace.id, env.user.id, first)).status == "queued"
            with pytest.raises(ConflictError):
                await repository.read_result(env.workspace.id, env.user.id, first)
            with pytest.raises(NotFoundError):
                await repository.read_state(env.workspace.id, uuid4(), first)
            with pytest.raises(ConflictError):
                await _enqueue(env, key, now, "different")
    finally:
        await _cleanup(sessions, env)


async def test_duplicate_delivery_timeout_and_recovery(engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(expense_preview_tasks, "SessionFactory", sessions)
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        now = datetime.now(UTC)
        job_id = await _enqueue(env, uuid4(), now)
        lost_id = await _enqueue(env, uuid4(), now)
        timeout_id = await _enqueue(env, uuid4(), now)

    class SlowRecognizer(MockReceiptExtractor):
        calls = 0

        async def extract(
            self, image: RecognitionImage, *, categories: tuple[RecognitionCategory, ...]
        ) -> PhotoExtraction:
            self.calls += 1
            await asyncio.sleep(0.05)
            return await super().extract(image, categories=categories)

    try:
        fake = SlowRecognizer()
        await asyncio.gather(
            expense_preview_tasks.run_expense_preview(job_id, fake),
            expense_preview_tasks.run_expense_preview(job_id, fake),
        )
        assert fake.calls == 1
        async with sessions.begin() as session:
            repository = ExpensePreviewJobRepository(session)
            assert (await repository.read_result(env.workspace.id, env.user.id, job_id)).blocks
            assert (
                await session.scalar(
                    select(expense_preview_job_inputs.c.job_id).where(expense_preview_job_inputs.c.job_id == job_id)
                )
                is None
            )
            assert await repository.start(lost_id, now) is not None
            await repository.recover(now + timedelta(minutes=1), now - timedelta(hours=1))
            state = await repository.read_state(env.workspace.id, env.user.id, lost_id)
            assert state.status is ExpensePreviewJobStatus.FAILED
            assert state.error_code is ExpensePreviewJobError.INTERRUPTED
        monkeypatch.setattr(settings, "ai_expense_timeout", 0.01)
        await expense_preview_tasks.run_expense_preview(timeout_id, fake)
        async with sessions() as session:
            state = await ExpensePreviewJobRepository(session).read_state(env.workspace.id, env.user.id, timeout_id)
            assert state.status is ExpensePreviewJobStatus.FAILED
            assert state.error_code is ExpensePreviewJobError.TIMEOUT
    finally:
        await _cleanup(sessions, env)


async def test_pending_publication_survives_broker_failure(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(expense_preview_dispatcher, "SessionFactory", sessions)
    monkeypatch.setattr(settings, "ai_expense_publish_retry_seconds", 0)
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        now = datetime.now(UTC)
        job_id = await _enqueue(env, uuid4(), now)

    def offline(value: UUID) -> None:
        assert value == job_id
        raise ConnectionError

    publications: list[UUID] = []
    try:
        monkeypatch.setattr(expense_preview_dispatcher, "_publish", offline)
        await expense_preview_dispatcher.dispatch_once()
        async with sessions() as session:
            state = await ExpensePreviewJobRepository(session).read_state(env.workspace.id, env.user.id, job_id)
            assert state.status is ExpensePreviewJobStatus.QUEUED
        monkeypatch.setattr(expense_preview_dispatcher, "_publish", publications.append)
        await expense_preview_dispatcher.dispatch_once()
        await expense_preview_dispatcher.dispatch_once()
        assert publications == [job_id]
    finally:
        await _cleanup(sessions, env)


async def test_celery_runs_at_most_three_jobs(engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch) -> None:
    broker = os.environ.get("TEST_CELERY_BROKER_URL")
    if not broker:
        pytest.skip("TEST_CELERY_BROKER_URL не задан")
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(expense_preview_tasks, "SessionFactory", sessions)
    celery = expense_preview_tasks.app
    monkeypatch.setitem(celery.conf, "broker_url", broker)
    queue = f"expense_preview_test_{uuid4().hex}"
    release = get_context("fork").Event()

    class BlockingRecognizer(MockReceiptExtractor):
        async def extract(
            self, image: RecognitionImage, *, categories: tuple[RecognitionCategory, ...]
        ) -> PhotoExtraction:
            await asyncio.to_thread(release.wait)
            return await super().extract(image, categories=categories)

    monkeypatch.setattr(expense_preview_tasks, "get_expense_recognizer", BlockingRecognizer)
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        now = datetime.now(UTC)
        jobs = [await _enqueue(env, uuid4(), now) for _ in range(4)]

    async def statuses() -> list[ExpensePreviewJobStatus]:
        async with sessions() as session:
            repository = ExpensePreviewJobRepository(session)
            return [(await repository.read_state(env.workspace.id, env.user.id, job)).status for job in jobs]

    async def wait_for(state: ExpensePreviewJobStatus, count: int) -> None:
        for _ in range(400):
            if (await statuses()).count(state) == count:
                return
            await asyncio.sleep(0.05)
        pytest.fail(f"Не дождались {count} заданий в состоянии {state}")

    try:
        with start_worker(celery, pool="prefork", concurrency=3, queues=[queue], perform_ping_check=False):
            try:
                for job in jobs:
                    celery.send_task(expense_preview_tasks.TASK_NAME, args=[str(job)], queue=queue)
                await wait_for(ExpensePreviewJobStatus.RUNNING, 3)
                assert (await statuses()).count(ExpensePreviewJobStatus.QUEUED) == 1
                await asyncio.sleep(0.15)
                assert (await statuses()).count(ExpensePreviewJobStatus.RUNNING) == 3
                release.set()
                await wait_for(ExpensePreviewJobStatus.SUCCEEDED, 4)
            finally:
                release.set()
    finally:
        await _cleanup(sessions, env)


async def test_removed_job_drops_late_result_and_skips_remaining_photos(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(expense_preview_tasks, "SessionFactory", sessions)
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        now = datetime.now(UTC)
        repository = ExpensePreviewJobRepository(session)
        data = _input(env)
        job_id = await repository.enqueue(
            job_id=uuid4(),
            workspace_id=env.workspace.id,
            user_id=env.user.id,
            key=uuid4(),
            fingerprint="two photos",
            data=data.model_copy(update={"images": data.images * 2}),
            now=now,
        )

    class DeletingExtractor(MockReceiptExtractor):
        calls = 0

        async def extract(
            self, image: RecognitionImage, *, categories: tuple[RecognitionCategory, ...]
        ) -> PhotoExtraction:
            self.calls += 1
            async with sessions.begin() as session:
                await ExpensePreviewJobRepository(session).remove(env.workspace.id, env.user.id, job_id)
            return await super().extract(image, categories=categories)

    try:
        extractor = DeletingExtractor()
        await expense_preview_tasks.run_expense_preview(job_id, extractor)
        assert extractor.calls == 1
        async with sessions() as session:
            repository = ExpensePreviewJobRepository(session)
            with pytest.raises(NotFoundError):
                await repository.read_state(env.workspace.id, env.user.id, job_id)
            jobs, total = await repository.list_jobs(env.workspace.id, env.user.id, 10, 0)
            assert jobs == []
            assert total == 0
    finally:
        await _cleanup(sessions, env)
