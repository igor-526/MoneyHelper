import asyncio
import logging
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from multiprocessing import get_context
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from celery.contrib.testing.worker import start_worker
from sqlalchemy import delete, func, inspect, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from core.entities import ExpensePreviewJobError, ExpensePreviewJobStatus, StoredFile
from core.exceptions import ConflictError, FiscalReceiptError, NotFoundError, ReceiptRecognitionError
from core.schemas import (
    ExpensePreviewContext,
    ExpensePreviewJobFile,
    ExpensePreviewJobInput,
    ExtractedPosition,
    ExtractedReceipt,
    PhotoExtraction,
    QRRefinement,
    RecognitionCategory,
    RecognitionImage,
)
from core.schemas.api import ExpensePreviewJobRequest
from core.schemas.projections.receipt_extraction import RefinedQRRow
from depends import services
from models import (
    currencies,
    expense_preview_job_failures,
    expense_preview_job_files,
    expense_preview_job_inputs,
    expense_preview_jobs,
    expense_preview_outbox,
    files,
    users,
)
from repositories import ExpensePreviewJobRepository, FileRepository
from settings import settings
from tests.fakes import InMemoryS3Storage, MockReceiptExtractor
from tests.infrastructure.test_expense_service import Environment
from utils import expense_preview_dispatcher, expense_preview_tasks


async def _seed_files(
    session: AsyncSession, workspace_id: UUID, count: int = 1, storage: InMemoryS3Storage | None = None
) -> list[StoredFile]:
    repo = FileRepository(session)
    seeded: list[StoredFile] = []
    for index in range(count):
        file_id = uuid4()
        stored_name = f"{file_id.hex[:8]}_receipt_{index}.png"
        stored = StoredFile(
            id=file_id,
            workspace_id=workspace_id,
            original_filename=f"receipt_{index}.png",
            stored_filename=stored_name,
            storage_key=f"{workspace_id}/{stored_name}",
            content_type="image/png",
            size_bytes=16,
            image_width=10,
            image_height=10,
            is_animated=False,
            created_at=datetime.now(UTC),
        )
        assert await repo.try_create(stored)
        if storage is not None:
            storage.objects[stored.storage_key] = (b"fake", stored.content_type)
        seeded.append(stored)
    return seeded


def _input(env: Environment, seeded_files: list[StoredFile]) -> ExpensePreviewJobInput:
    return ExpensePreviewJobInput(
        request=ExpensePreviewJobRequest(
            wallet_id=env.cny_wallet.id,
            category_ids=[],
            wallet_amount=Decimal(10),
        ),
        context=ExpensePreviewContext(
            currency=env.cny.model_copy(update={"code": "CNY"}),
            auto_topup_currency=None,
            categories=(RecognitionCategory(id=env.expense.id, path=env.expense.name),),
        ),
        files=tuple(
            ExpensePreviewJobFile(file_id=f.id, storage_key=f.storage_key, content_type=f.content_type)
            for f in seeded_files
        ),
    )


async def _enqueue(
    env: Environment,
    key: UUID,
    now: datetime,
    seeded_files: list[StoredFile],
    fingerprint: str = "same",
) -> UUID:
    return await ExpensePreviewJobRepository(env.session).enqueue(
        job_id=uuid4(),
        workspace_id=env.workspace.id,
        user_id=env.user.id,
        key=key,
        fingerprint=fingerprint,
        data=_input(env, seeded_files),
        now=now,
    )


async def _cleanup(
    sessions: async_sessionmaker[AsyncSession], env: Environment, file_ids: list[UUID] | None = None
) -> None:
    async with sessions.begin() as session:
        await session.execute(delete(users).where(users.c.id == env.user.id))
        await session.execute(delete(currencies).where(currencies.c.id.in_([env.cny.id, env.rub.id])))
        if file_ids:
            await session.execute(delete(files).where(files.c.id.in_(file_ids)))


async def test_enqueue_is_atomic_and_concurrently_idempotent(engine: AsyncEngine) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        seeded = await _seed_files(session, env.workspace.id)
    now, key = datetime.now(UTC), uuid4()

    async def enqueue() -> UUID:
        async with sessions.begin() as session:
            env.session = session
            return await _enqueue(env, key, now, seeded)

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
                await _enqueue(env, key, now, seeded, "different")
    finally:
        await _cleanup(sessions, env, [f.id for f in seeded])


@pytest.mark.parametrize("via_recovery", [False, True])
async def test_legacy_jobs_are_interrupted_without_provider_calls(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, via_recovery: bool
) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(expense_preview_tasks, "SessionFactory", sessions)
    monkeypatch.setattr(expense_preview_dispatcher, "SessionFactory", sessions)
    monkeypatch.setattr(expense_preview_dispatcher, "_publish", lambda _: None)
    storage = InMemoryS3Storage()
    recognizer = MockReceiptExtractor()
    extract = AsyncMock(wraps=recognizer.extract)
    monkeypatch.setattr(recognizer, "extract", extract)
    now = datetime.now(UTC)
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        seeded = await _seed_files(session, env.workspace.id)
        legacy_id = await _enqueue(env, uuid4(), now, seeded)
        await session.execute(delete(expense_preview_job_files).where(expense_preview_job_files.c.job_id == legacy_id))
        if via_recovery:
            await session.execute(
                update(expense_preview_jobs)
                .where(expense_preview_jobs.c.id == legacy_id)
                .values(
                    status=ExpensePreviewJobStatus.RUNNING,
                    started_at=now,
                )
            )
    try:
        if via_recovery:
            await expense_preview_dispatcher.dispatch_once()
            await expense_preview_dispatcher.dispatch_once()
            (record,) = [entry for entry in caplog.records if str(legacy_id) in entry.getMessage()]
            assert record.levelno == logging.WARNING
            assert "code=interrupted stage=null file_number=null" in record.getMessage()
        await expense_preview_tasks.run_expense_preview(legacy_id, recognizer, storage)
        extract.assert_not_awaited()
        assert not storage.objects
        async with sessions() as session:
            repository = ExpensePreviewJobRepository(session)
            state = await repository.read_state(env.workspace.id, env.user.id, legacy_id)
            assert state.status is ExpensePreviewJobStatus.FAILED
            assert state.error_code is ExpensePreviewJobError.INTERRUPTED
            assert (
                await session.scalar(
                    select(expense_preview_job_inputs.c.job_id).where(expense_preview_job_inputs.c.job_id == legacy_id)
                )
                is None
            )
            assert (
                await session.scalar(
                    select(expense_preview_outbox.c.job_id).where(expense_preview_outbox.c.job_id == legacy_id)
                )
                is None
            )
    finally:
        await _cleanup(sessions, env, [stored.id for stored in seeded])


async def test_duplicate_delivery_timeout_and_recovery(engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(expense_preview_tasks, "SessionFactory", sessions)
    storage = InMemoryS3Storage()
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        now = datetime.now(UTC)
        seeded = await _seed_files(session, env.workspace.id, storage=storage)
        job_id = await _enqueue(env, uuid4(), now, seeded)
        lost_id = await _enqueue(env, uuid4(), now, seeded)
        timeout_id = await _enqueue(env, uuid4(), now, seeded)

    class SlowRecognizer(MockReceiptExtractor):
        calls = 0

        async def extract(
            self, image: RecognitionImage, *, categories: tuple[RecognitionCategory, ...], comment: str | None = None
        ) -> PhotoExtraction:
            self.calls += 1
            await asyncio.sleep(0.05)
            return await super().extract(image, categories=categories)

    try:
        fake = SlowRecognizer()
        await asyncio.gather(
            expense_preview_tasks.run_expense_preview(job_id, fake, storage),
            expense_preview_tasks.run_expense_preview(job_id, fake, storage),
        )
        assert fake.calls == 1
        async with sessions.begin() as session:
            repository = ExpensePreviewJobRepository(session)
            assert (await repository.read_result(env.workspace.id, env.user.id, job_id)).blocks
            input_rows = select(expense_preview_job_inputs.c.job_id).where(
                expense_preview_job_inputs.c.job_id == job_id
            )
            assert await session.scalar(input_rows) == job_id
            assert await repository.start(lost_id, now) is not None
            await repository.recover(now + timedelta(minutes=1), now - timedelta(hours=1))
            state = await repository.read_state(env.workspace.id, env.user.id, lost_id)
            assert state.status is ExpensePreviewJobStatus.FAILED
            assert state.error_code is ExpensePreviewJobError.INTERRUPTED
        monkeypatch.setattr(settings, "ai_expense_timeout", 0.01)
        await expense_preview_tasks.run_expense_preview(timeout_id, fake, storage)
        async with sessions() as session:
            state = await ExpensePreviewJobRepository(session).read_state(env.workspace.id, env.user.id, timeout_id)
            assert state.status is ExpensePreviewJobStatus.FAILED
            assert state.error_code is ExpensePreviewJobError.TIMEOUT
    finally:
        await _cleanup(sessions, env, [f.id for f in seeded])


@pytest.mark.parametrize(
    "code",
    [ExpensePreviewJobError.NO_PRICES, ExpensePreviewJobError.INVALID_RESPONSE, ExpensePreviewJobError.PROVIDER_ERROR],
)
async def test_refine_overwrites_result_and_keeps_previous_on_failure(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch, code: ExpensePreviewJobError
) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(expense_preview_tasks, "SessionFactory", sessions)
    storage = InMemoryS3Storage()
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        now = datetime.now(UTC)
        seeded = await _seed_files(session, env.workspace.id, storage=storage)
        job_id = await _enqueue(env, uuid4(), now, seeded)

    class FailingRefine(MockReceiptExtractor):
        async def refine(self, *args: object, **kwargs: object) -> PhotoExtraction:
            raise ReceiptRecognitionError(code, "Сбой доработки")

    try:
        await expense_preview_tasks.run_expense_preview(job_id, MockReceiptExtractor(), storage)
        async with sessions.begin() as session:
            repository = ExpensePreviewJobRepository(session)
            first = await repository.read_result(env.workspace.id, env.user.id, job_id)
            await repository.begin_refine(env.workspace.id, env.user.id, job_id, "Всё в еду", now)
            state = await repository.read_state(env.workspace.id, env.user.id, job_id)
            assert state.status is ExpensePreviewJobStatus.QUEUED
            with pytest.raises(ConflictError):
                await repository.begin_refine(env.workspace.id, env.user.id, job_id, "Ещё", now)
        await expense_preview_tasks.run_expense_preview(job_id, FailingRefine(), storage)
        async with sessions.begin() as session:
            repository = ExpensePreviewJobRepository(session)
            state = await repository.read_state(env.workspace.id, env.user.id, job_id)
            assert state.status is ExpensePreviewJobStatus.SUCCEEDED
            assert state.refine_error_code is code
            assert state.error_code is None
            assert await repository.read_result(env.workspace.id, env.user.id, job_id) == first
            await repository.begin_refine(env.workspace.id, env.user.id, job_id, "Повтор", now)
            assert await repository.start(job_id, now) is not None
            assert job_id in await repository.recover(now, now)
            interrupted = await repository.read_state(env.workspace.id, env.user.id, job_id)
            assert interrupted.status is ExpensePreviewJobStatus.SUCCEEDED
            assert interrupted.refine_error_code is ExpensePreviewJobError.INTERRUPTED
            assert interrupted.error_code is None
            assert await repository.read_result(env.workspace.id, env.user.id, job_id) == first
            await repository.begin_refine(env.workspace.id, env.user.id, job_id, "Следующая попытка", now)
        await expense_preview_tasks.run_expense_preview(job_id, MockReceiptExtractor(), storage)
        async with sessions.begin() as session:
            repository = ExpensePreviewJobRepository(session)
            state = await repository.read_state(env.workspace.id, env.user.id, job_id)
            assert state.status is ExpensePreviewJobStatus.SUCCEEDED
            assert state.refine_error_code is None
            refined = await repository.read_result(env.workspace.id, env.user.id, job_id)
            (block,) = refined.blocks
            (item,) = block.items
            assert item.category_id == env.expense.id
            assert item.comment is None
            assert [row.name for row in item.positions] == ["Рис с курицей", "Зелёный чай"]
    finally:
        await _cleanup(sessions, env, [f.id for f in seeded])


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
        seeded = await _seed_files(session, env.workspace.id)
        job_id = await _enqueue(env, uuid4(), now, seeded)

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
        await _cleanup(sessions, env, [f.id for f in seeded])


@pytest.mark.parametrize(
    ("temporary_error", "classification_error"),
    [
        (ExpensePreviewJobError.QR_PENDING, ExpensePreviewJobError.INVALID_RESPONSE),
        (ExpensePreviewJobError.QR_RATE_LIMIT, ExpensePreviewJobError.PROVIDER_ERROR),
        (ExpensePreviewJobError.PROVIDER_ERROR, ExpensePreviewJobError.PROVIDER_ERROR),
    ],
)
async def test_qr_worker_retry_preserves_snapshot_and_refines_without_provider(
    engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    temporary_error: ExpensePreviewJobError,
    classification_error: ExpensePreviewJobError,
) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(expense_preview_tasks, "SessionFactory", sessions)
    now = datetime.now(UTC)
    qrraw = "t=20261229T1200&s=20.00&fn=1234567890123456&i=1&fp=2&n=1"
    receipt = ExtractedReceipt(
        currency="RUB",
        occurred_at=now.date(),
        total=Decimal("20"),
        positions=[
            ExtractedPosition(
                row_id="1", name="Чай", quantity="1", fiscal_quantity=Decimal(1), fiscal_unit="шт", amount=Decimal(20)
            ),
            ExtractedPosition(row_id="2", name="Кофе", quantity="2", fiscal_quantity=Decimal(2), amount=Decimal(0)),
        ],
    )
    fetch_receipt = AsyncMock(side_effect=[FiscalReceiptError(temporary_error), receipt])

    class Fiscal:
        fetch = staticmethod(fetch_receipt)

    fiscal = Fiscal()
    monkeypatch.setattr(services, "get_fiscal_receipt_client", lambda: fiscal)
    extractor = MockReceiptExtractor()
    classify = AsyncMock(
        wraps=extractor.classify, side_effect=[ReceiptRecognitionError(classification_error, "Сбой классификации")]
    )
    monkeypatch.setattr(extractor, "classify", classify)
    storage = InMemoryS3Storage()
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        repository = ExpensePreviewJobRepository(session)
        data = _input(env, []).model_copy(update={"qrraw": qrraw})
        key = uuid4()

        async def enqueue(fingerprint: str) -> UUID:
            return await repository.enqueue(
                job_id=uuid4(),
                workspace_id=env.workspace.id,
                user_id=env.user.id,
                key=key,
                data=data,
                now=now,
                fingerprint=fingerprint,
            )

        job_id = await enqueue("qr")
        assert await enqueue("qr") == job_id
        with pytest.raises(ConflictError):
            await enqueue("other")
        outbox_count = await session.scalar(
            select(func.count()).select_from(expense_preview_outbox).where(expense_preview_outbox.c.job_id == job_id)
        )
        assert outbox_count == 1
        file_count = await session.scalar(
            select(func.count())
            .select_from(expense_preview_job_files)
            .where(expense_preview_job_files.c.job_id == job_id)
        )
        assert file_count == 0

    owner = (env.workspace.id, env.user.id, job_id)

    async def retry(*, qr_enabled: bool) -> bool:
        async with sessions.begin() as session:
            try:
                await ExpensePreviewJobRepository(session).retry(
                    *owner, datetime.now(UTC), qr_enabled=qr_enabled, llm_enabled=True
                )
            except ConflictError:
                return False
            return True

    async def run() -> None:
        await expense_preview_tasks.run_expense_preview(job_id, extractor, storage)

    try:
        await run()
        async with sessions() as session:
            assert (await ExpensePreviewJobRepository(session).read_state(*owner)).error_code is temporary_error
            assert (
                await session.scalar(
                    select(expense_preview_job_inputs.c.extracted).where(expense_preview_job_inputs.c.job_id == job_id)
                )
                is None
            )
        assert sorted(await asyncio.gather(retry(qr_enabled=True), retry(qr_enabled=True))) == [False, True]
        await run()
        async with sessions() as session:
            state = await ExpensePreviewJobRepository(session).read_state(*owner)
            assert state.error_code is classification_error
            with pytest.raises(ConflictError):
                await ExpensePreviewJobRepository(session).read_result(*owner)
            assert await session.scalar(
                select(expense_preview_job_inputs.c.extracted).where(expense_preview_job_inputs.c.job_id == job_id)
            ) == [receipt.model_dump(mode="json")]
            old_started_at = await session.scalar(
                select(expense_preview_jobs.c.started_at).where(expense_preview_jobs.c.id == job_id)
            )
            assert old_started_at is not None
        assert await retry(qr_enabled=False)
        classify.side_effect = None

        async def classify_after_stale_attempt(*args, **kwargs):
            async with sessions.begin() as session:
                repository = ExpensePreviewJobRepository(session)
                assert not await repository.save_extracted(job_id, old_started_at, [])
                await repository.finish(
                    job_id, started_at=old_started_at, result=None, error=ExpensePreviewJobError.INTERRUPTED
                )
            return await MockReceiptExtractor().classify(*args, **kwargs)

        classify.side_effect = classify_after_stale_attempt
        await run()
        async with sessions.begin() as session:
            repository = ExpensePreviewJobRepository(session)
            first = await repository.read_result(*owner)
            assert first.blocks[0].items[0].positions[0].unit == "шт"
            await repository.begin_refine(*owner, "Измени единицу", datetime.now(UTC))

        refine = AsyncMock(
            side_effect=[
                ReceiptRecognitionError(ExpensePreviewJobError.PROVIDER_ERROR, "Сбой доработки"),
                QRRefinement(
                    rows=[RefinedQRRow(row_id="1", unit="кг", quantity=Decimal(2)), RefinedQRRow(row_id="2")]
                ),
            ]
        )
        monkeypatch.setattr(extractor, "refine_qr", refine)
        await run()
        async with sessions.begin() as session:
            repository = ExpensePreviewJobRepository(session)
            assert (await repository.read_state(*owner)).refine_error_code is ExpensePreviewJobError.PROVIDER_ERROR
            assert await repository.read_result(*owner) == first
            await repository.begin_refine(*owner, "Два килограмма", datetime.now(UTC))
        await run()
        async with sessions() as session:
            result = await ExpensePreviewJobRepository(session).read_result(*owner)
            position = result.blocks[0].items[0].positions[0]
            assert (position.unit, position.quantity, position.source_amount) == ("кг", Decimal(2), Decimal(20))
        assert fetch_receipt.await_count == 2
        assert classify.await_count == 2
        assert not storage.get_calls
    finally:
        await _cleanup(sessions, env)


async def test_celery_runs_at_most_two_jobs(engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch) -> None:
    broker = os.environ.get("TEST_CELERY_BROKER_URL")
    if not broker:
        pytest.skip("TEST_CELERY_BROKER_URL не задан")
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(expense_preview_tasks, "SessionFactory", sessions)
    celery = expense_preview_tasks.app
    monkeypatch.setitem(celery.conf, "broker_url", broker)
    queue = f"expense_preview_test_{uuid4().hex}"
    release = get_context("fork").Event()
    storage = InMemoryS3Storage()

    class BlockingRecognizer(MockReceiptExtractor):
        async def extract(
            self, image: RecognitionImage, *, categories: tuple[RecognitionCategory, ...], comment: str | None = None
        ) -> PhotoExtraction:
            await asyncio.to_thread(release.wait)
            return await super().extract(image, categories=categories)

    monkeypatch.setattr(expense_preview_tasks, "get_receipt_extractor", BlockingRecognizer)
    monkeypatch.setattr(expense_preview_tasks, "get_s3_storage", lambda: storage)
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        now = datetime.now(UTC)
        seeded = await _seed_files(session, env.workspace.id, storage=storage)
        jobs = [await _enqueue(env, uuid4(), now, seeded) for _ in range(3)]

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
        with start_worker(
            celery,
            pool="prefork",
            concurrency=2,
            queues=[queue],
            perform_ping_check=False,
            max_tasks_per_child=20,
        ):
            try:
                for job in jobs:
                    celery.send_task(expense_preview_tasks.TASK_NAME, args=[str(job)], queue=queue)
                await wait_for(ExpensePreviewJobStatus.RUNNING, 2)
                assert (await statuses()).count(ExpensePreviewJobStatus.QUEUED) == 1
                await asyncio.sleep(0.15)
                assert (await statuses()).count(ExpensePreviewJobStatus.RUNNING) == 2
                release.set()
                await wait_for(ExpensePreviewJobStatus.SUCCEEDED, 3)
            finally:
                release.set()
    finally:
        await _cleanup(sessions, env, [f.id for f in seeded])


async def test_removed_job_drops_late_result_and_skips_remaining_photos(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(expense_preview_tasks, "SessionFactory", sessions)
    storage = InMemoryS3Storage()
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        now = datetime.now(UTC)
        seeded = await _seed_files(session, env.workspace.id, count=2, storage=storage)
        repository = ExpensePreviewJobRepository(session)
        job_id = await repository.enqueue(
            job_id=uuid4(),
            workspace_id=env.workspace.id,
            user_id=env.user.id,
            key=uuid4(),
            fingerprint="two photos",
            data=_input(env, seeded),
            now=now,
        )

    class DeletingExtractor(MockReceiptExtractor):
        calls = 0

        async def extract(
            self, image: RecognitionImage, *, categories: tuple[RecognitionCategory, ...], comment: str | None = None
        ) -> PhotoExtraction:
            self.calls += 1
            async with sessions.begin() as session:
                await ExpensePreviewJobRepository(session).remove(env.workspace.id, env.user.id, job_id)
            return await super().extract(image, categories=categories)

    try:
        extractor = DeletingExtractor()
        await expense_preview_tasks.run_expense_preview(job_id, extractor, storage)
        assert extractor.calls == 1
        assert len(storage.get_calls) == 1
        async with sessions() as session:
            repository = ExpensePreviewJobRepository(session)
            with pytest.raises(NotFoundError):
                await repository.read_state(env.workspace.id, env.user.id, job_id)
            jobs, total = await repository.list_jobs(env.workspace.id, env.user.id, 10, 0)
            assert jobs == []
            assert total == 0
            leftover = await session.scalar(
                select(expense_preview_job_failures.c.job_id).where(expense_preview_job_failures.c.job_id == job_id)
            )
            assert leftover is None
    finally:
        await _cleanup(sessions, env, [f.id for f in seeded])


def _public_payload(value: object) -> str:
    if hasattr(value, "model_dump"):
        return str(value.model_dump(mode="json"))
    return str(value)


async def test_failure_diagnostics_table_lifecycle(engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(expense_preview_tasks, "SessionFactory", sessions)
    monkeypatch.setattr(expense_preview_dispatcher, "SessionFactory", sessions)
    monkeypatch.setattr(expense_preview_dispatcher, "_publish", lambda _: None)
    storage = InMemoryS3Storage()
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        now = datetime.now(UTC)
        seeded = await _seed_files(session, env.workspace.id, storage=storage)
        job_id = await _enqueue(env, uuid4(), now, seeded)

    try:
        async with engine.connect() as connection:
            columns = await connection.run_sync(
                lambda sync: {column["name"] for column in inspect(sync).get_columns("expense_preview_job_failures")}
            )
            indexes = await connection.run_sync(
                lambda sync: {index["name"] for index in inspect(sync).get_indexes("expense_preview_job_failures")}
            )
        assert {"id", "job_id", "metadata", "raw_response", "created_at"} <= columns
        assert "ix_expense_preview_job_failures_created_at" in indexes

        class FailingExtractor(MockReceiptExtractor):
            async def extract(self, *args: object, **kwargs: object) -> PhotoExtraction:
                raise ReceiptRecognitionError(
                    ExpensePreviewJobError.INVALID_RESPONSE,
                    "Сбой извлечения",
                    raw_response="сырой-ответ-модели",
                )

        await expense_preview_tasks.run_expense_preview(job_id, FailingExtractor(), storage)
        async with sessions() as session:
            repository = ExpensePreviewJobRepository(session)
            state = await repository.read_state(env.workspace.id, env.user.id, job_id)
            listed, _ = await repository.list_jobs(env.workspace.id, env.user.id, 10, 0)
            assert state.status is ExpensePreviewJobStatus.FAILED
            public = _public_payload(state) + _public_payload(listed[0])
            assert "metadata" not in public
            assert "сырой-ответ-модели" not in public
            assert "raw_response" not in public
            with pytest.raises(ConflictError):
                await repository.read_result(env.workspace.id, env.user.id, job_id)
            row = (
                (
                    await session.execute(
                        select(expense_preview_job_failures).where(expense_preview_job_failures.c.job_id == job_id)
                    )
                )
                .mappings()
                .one()
            )
            assert row["raw_response"] == "сырой-ответ-модели"
            assert row["payload"]["stage"] == "extract_photo"

        success_id = None
        async with sessions.begin() as session:
            env.session = session
            success_id = await _enqueue(env, uuid4(), datetime.now(UTC), seeded)
        await expense_preview_tasks.run_expense_preview(success_id, MockReceiptExtractor(), storage)
        async with sessions.begin() as session:
            repository = ExpensePreviewJobRepository(session)
            assert (
                await session.scalar(
                    select(expense_preview_job_failures.c.id).where(
                        expense_preview_job_failures.c.job_id == success_id
                    )
                )
                is None
            )
            first = await repository.read_result(env.workspace.id, env.user.id, success_id)
            await repository.begin_refine(env.workspace.id, env.user.id, success_id, "Исправь", datetime.now(UTC))

        class FailingRefine(MockReceiptExtractor):
            async def refine(self, *args: object, **kwargs: object) -> PhotoExtraction:
                raise ReceiptRecognitionError(ExpensePreviewJobError.PROVIDER_ERROR, "Сбой доработки")

        await expense_preview_tasks.run_expense_preview(success_id, FailingRefine(), storage)
        async with sessions() as session:
            repository = ExpensePreviewJobRepository(session)
            state = await repository.read_state(env.workspace.id, env.user.id, success_id)
            result = await repository.read_result(env.workspace.id, env.user.id, success_id)
            assert state.status is ExpensePreviewJobStatus.SUCCEEDED
            assert state.refine_error_code is ExpensePreviewJobError.PROVIDER_ERROR
            public = _public_payload(state) + _public_payload(result)
            assert "raw_response" not in public
            row = (
                await session.execute(
                    select(expense_preview_job_failures.c.payload).where(
                        expense_preview_job_failures.c.job_id == success_id
                    )
                )
            ).scalar_one()
            assert row["stage"] == "refine"
            assert await repository.read_result(env.workspace.id, env.user.id, success_id) == first

        stale_created = datetime.now(UTC) - timedelta(days=8)
        async with sessions.begin() as session:
            await session.execute(
                update(expense_preview_job_failures)
                .where(expense_preview_job_failures.c.job_id == job_id)
                .values(created_at=stale_created)
            )
        await expense_preview_dispatcher.dispatch_once()
        async with sessions.begin() as session:
            repository = ExpensePreviewJobRepository(session)
            assert (
                await session.scalar(
                    select(expense_preview_job_failures.c.id).where(expense_preview_job_failures.c.job_id == job_id)
                )
                is None
            )
            state = await repository.read_state(env.workspace.id, env.user.id, job_id)
            assert state.status is ExpensePreviewJobStatus.FAILED
            assert state.error_code is ExpensePreviewJobError.INVALID_RESPONSE
            await repository.remove(env.workspace.id, env.user.id, success_id)
            assert (
                await session.scalar(
                    select(expense_preview_job_failures.c.id).where(
                        expense_preview_job_failures.c.job_id == success_id
                    )
                )
                is None
            )
    finally:
        await _cleanup(sessions, env, [f.id for f in seeded])


async def test_recover_writes_empty_failure_and_diagnostics_error_keeps_job(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(expense_preview_tasks, "SessionFactory", sessions)
    storage = InMemoryS3Storage()
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        now = datetime.now(UTC)
        seeded = await _seed_files(session, env.workspace.id, storage=storage)
        lost_id = await _enqueue(env, uuid4(), now, seeded)
        failed_id = await _enqueue(env, uuid4(), now, seeded)

    try:
        async with sessions.begin() as session:
            repository = ExpensePreviewJobRepository(session)
            assert await repository.start(lost_id, now) is not None
            assert lost_id in await repository.recover(now + timedelta(minutes=1), now - timedelta(hours=1))
            row = (
                (
                    await session.execute(
                        select(expense_preview_job_failures).where(expense_preview_job_failures.c.job_id == lost_id)
                    )
                )
                .mappings()
                .one()
            )
            assert row["raw_response"] == ""
            assert row["payload"]["stage"] is None
            assert row["payload"]["model"] is None

        async def boom(self: ExpensePreviewJobRepository, job_id: UUID, record: object) -> bool:
            try:
                async with self._session.begin_nested():
                    raise RuntimeError("diagnostics")
            except RuntimeError:
                return True
            return False

        monkeypatch.setattr(ExpensePreviewJobRepository, "_save_failure", boom)

        class FailingExtractor(MockReceiptExtractor):
            async def extract(self, *args: object, **kwargs: object) -> PhotoExtraction:
                raise ReceiptRecognitionError(ExpensePreviewJobError.PROVIDER_ERROR, "Сбой")

        await expense_preview_tasks.run_expense_preview(failed_id, FailingExtractor(), storage)
        async with sessions() as session:
            state = await ExpensePreviewJobRepository(session).read_state(env.workspace.id, env.user.id, failed_id)
            assert state.status is ExpensePreviewJobStatus.FAILED
            assert state.error_code is ExpensePreviewJobError.PROVIDER_ERROR
    finally:
        await _cleanup(sessions, env, [f.id for f in seeded])
