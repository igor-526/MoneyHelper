from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from core.entities import Currency, StoredFile
from core.exceptions import ClientError, ExpensePreviewTooLargeError, NotFoundError, StorageOperationError
from core.protocols.expense_preview_job import LockedWalletSettings
from core.protocols.expense_recognizer import RecognitionCategory
from core.schemas.expense_preview import ExpensePreviewItem
from core.schemas.expense_preview_job import (
    ExpensePreviewBlock,
    ExpensePreviewConfirm,
    ExpensePreviewConfirmBlock,
    ExpensePreviewConfirmItem,
    ExpensePreviewJobFile,
    ExpensePreviewJobInput,
    ExpensePreviewJobRequest,
    ExpensePreviewJobResult,
)
from core.services.expense_preview import ExpensePreviewContext
from core.services.expense_preview_job import ExpensePreviewConfirmationService, validate_preview_files
from tests.fakes import FixedClock, InMemoryFileRepository, InMemoryObjectStorage
from tests.fakes.receipt_extractor import MockReceiptExtractor
from utils.expense_preview_tasks import recognize_preview


def _make_stored(
    workspace_id: UUID,
    *,
    filename: str = "receipt.jpg",
    content_type: str = "image/jpeg",
    size_bytes: int = 1000,
    image_width: int | None = 100,
    image_height: int | None = 100,
    is_animated: bool | None = False,
) -> StoredFile:
    fid = uuid4()
    return StoredFile(
        id=fid,
        workspace_id=workspace_id,
        original_filename=filename,
        stored_filename=f"{fid.hex[:8]}_{filename}",
        storage_key=f"{workspace_id}/{fid.hex[:8]}_{filename}",
        content_type=content_type,
        size_bytes=size_bytes,
        image_width=image_width,
        image_height=image_height,
        is_animated=is_animated,
        created_at=FixedClock().now(),
    )


async def test_validate_preview_files_preserves_order_and_checks_rules() -> None:
    repo = InMemoryFileRepository()
    ws = uuid4()
    f1 = repo.seed(_make_stored(ws, filename="a.jpg", content_type="image/jpeg"))
    f2 = repo.seed(_make_stored(ws, filename="b.webp", content_type="image/webp"))

    result = await validate_preview_files(repo, ws, [f2.id, f1.id], max_image_bytes=10_000, max_image_pixels=100_000)
    assert [item.file_id for item in result] == [f2.id, f1.id]

    with pytest.raises(ClientError, match="повторяться"):
        await validate_preview_files(repo, ws, [f1.id, f1.id], max_image_bytes=10_000, max_image_pixels=100_000)

    foreign = repo.seed(_make_stored(uuid4(), filename="c.png", content_type="image/png"))
    with pytest.raises(NotFoundError, match="Файл не найден"):
        await validate_preview_files(repo, ws, [foreign.id], max_image_bytes=10_000, max_image_pixels=100_000)

    gif = repo.seed(_make_stored(ws, filename="c.gif", content_type="image/gif"))
    with pytest.raises(ClientError, match="JPEG, PNG или WebP"):
        await validate_preview_files(repo, ws, [gif.id], max_image_bytes=10_000, max_image_pixels=100_000)

    animated = repo.seed(_make_stored(ws, filename="a.webp", content_type="image/webp", is_animated=True))
    with pytest.raises(ClientError, match="статичное"):
        await validate_preview_files(repo, ws, [animated.id], max_image_bytes=10_000, max_image_pixels=100_000)

    heavy = repo.seed(_make_stored(ws, filename="big.jpg", size_bytes=20_000))
    with pytest.raises(ExpensePreviewTooLargeError, match="размер"):
        await validate_preview_files(repo, ws, [heavy.id], max_image_bytes=10_000, max_image_pixels=100_000)

    huge = repo.seed(_make_stored(ws, filename="hd.jpg", image_width=1000, image_height=200))
    with pytest.raises(ExpensePreviewTooLargeError, match="разрешение"):
        await validate_preview_files(repo, ws, [huge.id], max_image_bytes=10_000, max_image_pixels=100_000)


async def test_confirmation_attaches_all_job_files_to_every_created_expense() -> None:
    ws_id, user_id, job_id, wallet_id = uuid4(), uuid4(), uuid4(), uuid4()
    cat1, cat2 = uuid4(), uuid4()
    f1, f2 = uuid4(), uuid4()
    preview_result = ExpensePreviewJobResult(
        wallet_id=wallet_id,
        wallet_amount=Decimal("30"),
        currency="RUB",
        blocks=[
            ExpensePreviewBlock(
                id="b1",
                occurred_at=date(2026, 12, 10),
                currency="RUB",
                receipt_total=Decimal("10"),
                items=[ExpensePreviewItem(category_id=cat1, amount=Decimal("10"))],
                needs_wallet_amount=False,
            ),
            ExpensePreviewBlock(
                id="b2",
                occurred_at=date(2026, 12, 10),
                currency="RUB",
                receipt_total=Decimal("20"),
                items=[ExpensePreviewItem(category_id=cat2, amount=Decimal("20"))],
                needs_wallet_amount=False,
            ),
        ],
        warnings=[],
    )

    class StubConfirmRepo:
        def __init__(self) -> None:
            self.confirmed = False

        async def lock_confirmation(
            self, workspace_id: UUID, uid: UUID, jid: UUID
        ) -> tuple[ExpensePreviewJobResult | None, UUID | None, str | None, list[UUID] | None]:
            return preview_result, None, None, None

        async def lock_wallet_settings(
            self, workspace_id: UUID, wid: UUID, *, lock_workspace: bool
        ) -> LockedWalletSettings:
            return LockedWalletSettings("RUB", "RUB", None)

        async def list_file_ids(self, jid: UUID) -> list[UUID]:
            return [f1, f2]

        async def mark_confirmed(
            self, jid: UUID, key: UUID, fingerprint: str, expense_ids: list[UUID], confirmed_at: datetime
        ) -> None:
            self.confirmed = True

    class RecordingExpenseWriter:
        def __init__(self) -> None:
            self.received_file_ids: list[list[UUID]] = []

        async def create_transaction(self, workspace_id: UUID, *, file_ids=(), **kwargs):
            self.received_file_ids.append(list(file_ids))

            class _Tx:
                id = uuid4()

            return _Tx()

    repo = StubConfirmRepo()
    writer = RecordingExpenseWriter()
    service = ExpensePreviewConfirmationService(repo, writer, FixedClock())
    body = ExpensePreviewConfirm(
        blocks=[
            ExpensePreviewConfirmBlock(
                id="b1",
                occurred_at=date(2026, 12, 10),
                wallet_amount=Decimal("10"),
                items=[ExpensePreviewConfirmItem(category_id=cat1, amount=Decimal("10"))],
            ),
            ExpensePreviewConfirmBlock(
                id="b2",
                occurred_at=date(2026, 12, 10),
                wallet_amount=Decimal("20"),
                items=[ExpensePreviewConfirmItem(category_id=cat2, amount=Decimal("20"))],
            ),
        ]
    )
    created_ids = await service.confirm(ws_id, user_id, job_id, uuid4(), body)
    assert len(created_ids) == 2
    assert writer.received_file_ids == [[f1, f2], [f1, f2]]
    assert repo.confirmed is True


async def test_recognize_preview_propagates_s3_read_error() -> None:
    storage = InMemoryObjectStorage(fail_get=True)
    data = ExpensePreviewJobInput(
        request=ExpensePreviewJobRequest(wallet_id=uuid4(), category_ids=[], wallet_amount=Decimal("10")),
        context=ExpensePreviewContext(
            Currency(id=uuid4(), name="USDT", code="USDT", decimal_places=2),
            None,
            (RecognitionCategory(uuid4(), "Еда"),),
        ),
        files=(ExpensePreviewJobFile(file_id=uuid4(), storage_key="ws/missing.png", content_type="image/png"),),
    )
    with pytest.raises(StorageOperationError):
        await recognize_preview(data, MockReceiptExtractor(), storage)
