from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest

from core.entities import StoredFile
from core.exceptions import ClientError, ExpensePreviewTooLargeError, NotFoundError
from core.protocols.repositories import ExpensePreviewJobRepositoryProtocol
from core.services import ExpensePreviewJobService
from tests.fakes import InMemoryFileRepository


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
        created_at=datetime.now(UTC),
    )


async def test_validate_preview_files_preserves_order_and_checks_rules() -> None:
    repo = InMemoryFileRepository()
    service = ExpensePreviewJobService(Mock(spec=ExpensePreviewJobRepositoryProtocol), repo)
    ws = uuid4()
    f1 = repo.seed(_make_stored(ws, filename="a.jpg", content_type="image/jpeg"))
    f2 = repo.seed(_make_stored(ws, filename="b.webp", content_type="image/webp"))

    result = await service.validate_files(ws, [f2.id, f1.id], max_image_bytes=10_000, max_image_pixels=100_000)
    assert [item.file_id for item in result] == [f2.id, f1.id]

    with pytest.raises(ClientError, match="повторяться"):
        await service.validate_files(ws, [f1.id, f1.id], max_image_bytes=10_000, max_image_pixels=100_000)

    foreign = repo.seed(_make_stored(uuid4(), filename="c.png", content_type="image/png"))
    with pytest.raises(NotFoundError, match="Файл не найден"):
        await service.validate_files(ws, [foreign.id], max_image_bytes=10_000, max_image_pixels=100_000)

    gif = repo.seed(_make_stored(ws, filename="c.gif", content_type="image/gif"))
    with pytest.raises(ClientError, match="JPEG, PNG или WebP"):
        await service.validate_files(ws, [gif.id], max_image_bytes=10_000, max_image_pixels=100_000)

    animated = repo.seed(_make_stored(ws, filename="a.webp", content_type="image/webp", is_animated=True))
    with pytest.raises(ClientError, match="статичное"):
        await service.validate_files(ws, [animated.id], max_image_bytes=10_000, max_image_pixels=100_000)

    heavy = repo.seed(_make_stored(ws, filename="big.jpg", size_bytes=20_000))
    with pytest.raises(ExpensePreviewTooLargeError, match="размер"):
        await service.validate_files(ws, [heavy.id], max_image_bytes=10_000, max_image_pixels=100_000)

    huge = repo.seed(_make_stored(ws, filename="hd.jpg", image_width=1000, image_height=200))
    with pytest.raises(ExpensePreviewTooLargeError, match="разрешение"):
        await service.validate_files(ws, [huge.id], max_image_bytes=10_000, max_image_pixels=100_000)
