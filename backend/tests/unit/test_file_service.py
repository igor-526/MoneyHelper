from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image

from core.exceptions import ConflictError, StorageOperationError
from core.services.file import MAX_NAME_ATTEMPTS, FileService
from tests.fakes import (
    FakeFileUrlBuilder,
    FixedClock,
    InMemoryFileRepository,
    InMemoryObjectStorage,
    SequentialIdGenerator,
)
from utils.s3_storage import PublicFileUrlBuilder


def _png_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (10, 10), (1, 2, 3)).save(buf, format="PNG")
    return buf.getvalue()


async def test_upload_generates_unique_names_and_workspace_isolated_keys() -> None:
    repo = InMemoryFileRepository()
    storage = InMemoryObjectStorage()
    url_builder = FakeFileUrlBuilder("http://localhost:9000/moneyhelper")
    service = FileService(
        files_reader=repo,
        files_writer=repo,
        storage=storage,
        url_builder=url_builder,
        clock=FixedClock(),
        ids=SequentialIdGenerator(),
        key_prefix="env/dev",
    )
    ws1, ws2 = uuid4(), uuid4()
    png = _png_bytes()

    first = await service.upload(ws1, original_filename="receipt.png", data=png)
    second = await service.upload(ws1, original_filename="receipt.png", data=png)
    third = await service.upload(ws1, original_filename="receipt.png", data=png)
    other_ws = await service.upload(ws2, original_filename="receipt.png", data=png)

    assert [first.filename, second.filename, third.filename] == [
        "receipt.png",
        "receipt_1.png",
        "receipt_2.png",
    ]
    assert other_ws.filename == "receipt.png"
    assert first.is_image is True
    assert first.content_type == "image/png"
    assert first.url == f"http://localhost:9000/moneyhelper/env/dev/{ws1}/receipt.png"
    assert second.url == f"http://localhost:9000/moneyhelper/env/dev/{ws1}/receipt_1.png"
    assert f"env/dev/{ws1}/receipt.png" in storage.objects
    assert f"env/dev/{ws1}/receipt_1.png" in storage.objects
    assert f"env/dev/{ws2}/receipt.png" in storage.objects


async def test_upload_retries_on_concurrent_name_conflict() -> None:
    repo = InMemoryFileRepository(conflict_attempts=2)
    storage = InMemoryObjectStorage()
    service = FileService(
        files_reader=repo,
        files_writer=repo,
        storage=storage,
        url_builder=FakeFileUrlBuilder(),
        clock=FixedClock(),
        ids=SequentialIdGenerator(),
    )
    ws = uuid4()
    attachment = await service.upload(ws, original_filename="invoice.pdf", data=b"%PDF-1.7\n")
    assert attachment.filename == "invoice.pdf"
    assert attachment.is_image is False
    assert len(storage.put_calls) == 1


async def test_upload_raises_conflict_after_exhausting_retries() -> None:
    repo = InMemoryFileRepository(conflict_attempts=MAX_NAME_ATTEMPTS)
    storage = InMemoryObjectStorage()
    service = FileService(
        files_reader=repo,
        files_writer=repo,
        storage=storage,
        url_builder=FakeFileUrlBuilder(),
        clock=FixedClock(),
        ids=SequentialIdGenerator(),
    )
    with pytest.raises(ConflictError):
        await service.upload(uuid4(), original_filename="invoice.pdf", data=b"%PDF-1.7\n")
    assert storage.put_calls == []


async def test_upload_propagates_storage_failure() -> None:
    repo = InMemoryFileRepository()
    storage = InMemoryObjectStorage(fail_put=True)
    service = FileService(
        files_reader=repo,
        files_writer=repo,
        storage=storage,
        url_builder=FakeFileUrlBuilder(),
        clock=FixedClock(),
        ids=SequentialIdGenerator(),
    )
    with pytest.raises(StorageOperationError):
        await service.upload(uuid4(), original_filename="invoice.pdf", data=b"%PDF-1.7\n")


def test_public_file_url_builder_encodes_key_segments() -> None:
    builder = PublicFileUrlBuilder("https://files.example.com/")
    assert builder.build_url("ws/чек 1.jpg") == "https://files.example.com/ws/%D1%87%D0%B5%D0%BA%201.jpg"
    assert PublicFileUrlBuilder("").build_url("/ws/a.png") == "/ws/a.png"
