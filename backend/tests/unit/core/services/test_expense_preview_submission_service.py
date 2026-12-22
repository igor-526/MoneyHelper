from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from core.entities import Currency, StoredFile
from core.exceptions import ExpensePreviewTooLargeError
from core.protocols.repositories import ExpensePreviewJobRepositoryProtocol
from core.schemas import ExpensePreviewContext, ExpensePreviewJobInput, ExpensePreviewLimits
from core.schemas.api import ExpensePreviewInput, ExpensePreviewJobRequest
from core.services import ExpensePreviewContextService, ExpensePreviewJobService, ExpensePreviewSubmissionService
from tests.fakes import InMemoryFileRepository

LIMITS = ExpensePreviewLimits(body_bytes=100_000, image_bytes=10_000, image_pixels=100_000)


class Scenario:
    def __init__(self) -> None:
        self.workspace_id = uuid4()
        self.user_id = uuid4()
        self.files = InMemoryFileRepository()
        self.repository = Mock(spec=ExpensePreviewJobRepositoryProtocol)
        self.repository.find_existing = AsyncMock(return_value=None)
        self.repository.enqueue = AsyncMock(side_effect=lambda **kwargs: kwargs["job_id"])
        self.context = Mock(spec=ExpensePreviewContextService)
        self.context.read = AsyncMock(
            return_value=ExpensePreviewContext(
                currency=Currency(id=uuid4(), code="RUB", name="Рубль", decimal_places=2),
                auto_topup_currency=None,
                categories=(),
            )
        )
        self.service = ExpensePreviewSubmissionService(
            ExpensePreviewJobService(self.repository, self.files), self.context, LIMITS
        )

    def seed_file(self, *, size_bytes: int = 1000) -> StoredFile:
        file_id = uuid4()
        return self.files.seed(
            StoredFile(
                id=file_id,
                workspace_id=self.workspace_id,
                original_filename="receipt.jpg",
                stored_filename=f"{file_id.hex[:8]}_receipt.jpg",
                storage_key=f"{self.workspace_id}/{file_id.hex[:8]}_receipt.jpg",
                content_type="image/jpeg",
                size_bytes=size_bytes,
                image_width=100,
                image_height=100,
                is_animated=False,
                created_at=datetime.now(UTC),
            )
        )


async def test_submit_enqueues_job_with_context_and_files() -> None:
    scenario = Scenario()
    stored = scenario.seed_file()
    wallet_id = uuid4()
    category_id = uuid4()
    body = ExpensePreviewInput(wallet_id=wallet_id, category_ids=[category_id], file_ids=[stored.id])

    job_id = await scenario.service.submit(scenario.workspace_id, scenario.user_id, uuid4(), body)

    scenario.context.read.assert_awaited_once_with(scenario.workspace_id, scenario.user_id, wallet_id, [category_id])
    enqueued = scenario.repository.enqueue.await_args.kwargs
    assert enqueued["job_id"] == job_id
    data: ExpensePreviewJobInput = enqueued["data"]
    assert data.request == ExpensePreviewJobRequest(wallet_id=wallet_id, category_ids=[category_id])
    assert data.context == scenario.context.read.return_value
    assert [file.file_id for file in data.files] == [stored.id]
    assert enqueued["fingerprint"] == ExpensePreviewJobService.fingerprint(data.request, [stored.id])


async def test_submit_returns_existing_job_without_reading_context() -> None:
    scenario = Scenario()
    stored = scenario.seed_file()
    existing = uuid4()
    scenario.repository.find_existing.return_value = existing
    body = ExpensePreviewInput(wallet_id=uuid4(), file_ids=[stored.id])

    assert await scenario.service.submit(scenario.workspace_id, scenario.user_id, uuid4(), body) == existing

    scenario.context.read.assert_not_awaited()
    scenario.repository.enqueue.assert_not_awaited()


async def test_submit_applies_image_limits_before_lookup() -> None:
    scenario = Scenario()
    stored = scenario.seed_file(size_bytes=LIMITS.image_bytes + 1)
    body = ExpensePreviewInput(wallet_id=uuid4(), file_ids=[stored.id])

    with pytest.raises(ExpensePreviewTooLargeError):
        await scenario.service.submit(scenario.workspace_id, scenario.user_id, uuid4(), body)

    scenario.repository.find_existing.assert_not_awaited()
