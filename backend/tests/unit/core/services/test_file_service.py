from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image

from core.exceptions import ClientError, ConflictError, FileTooLargeError, StorageOperationError
from core.services import MAX_NAME_ATTEMPTS, FileService
from tests.fakes import (
    FakeS3UrlBuilder,
    InMemoryFileRepository,
    InMemoryS3Storage,
)
from utils.s3 import S3UrlBuilder


def _png_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (10, 10), (1, 2, 3)).save(buf, format="PNG")
    return buf.getvalue()


async def test_upload_generates_unique_names_and_workspace_isolated_keys() -> None:
    repo = InMemoryFileRepository()
    storage = InMemoryS3Storage()
    url_builder = FakeS3UrlBuilder("http://localhost:9000/moneyhelper")
    service = FileService(
        files_reader=repo,
        files_writer=repo,
        storage=storage,
        url_builder=url_builder,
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
    storage = InMemoryS3Storage()
    service = FileService(
        files_reader=repo,
        files_writer=repo,
        storage=storage,
        url_builder=FakeS3UrlBuilder(),
    )
    ws = uuid4()
    attachment = await service.upload(ws, original_filename="invoice.pdf", data=b"%PDF-1.7\n")
    assert attachment.filename == "invoice.pdf"
    assert attachment.is_image is False
    assert len(storage.put_calls) == 1


async def test_upload_raises_conflict_after_exhausting_retries() -> None:
    repo = InMemoryFileRepository(conflict_attempts=MAX_NAME_ATTEMPTS)
    storage = InMemoryS3Storage()
    service = FileService(
        files_reader=repo,
        files_writer=repo,
        storage=storage,
        url_builder=FakeS3UrlBuilder(),
    )
    with pytest.raises(ConflictError):
        await service.upload(uuid4(), original_filename="invoice.pdf", data=b"%PDF-1.7\n")
    assert storage.put_calls == []


async def test_upload_propagates_storage_failure() -> None:
    repo = InMemoryFileRepository()
    storage = InMemoryS3Storage(fail_put=True)
    service = FileService(
        files_reader=repo,
        files_writer=repo,
        storage=storage,
        url_builder=FakeS3UrlBuilder(),
    )
    with pytest.raises(StorageOperationError):
        await service.upload(uuid4(), original_filename="invoice.pdf", data=b"%PDF-1.7\n")


def test_public_file_url_builder_encodes_key_segments() -> None:
    builder = S3UrlBuilder("https://files.example.com/")
    assert builder.build_url("ws/чек 1.jpg") == "https://files.example.com/ws/%D1%87%D0%B5%D0%BA%201.jpg"
    assert S3UrlBuilder("").build_url("/ws/a.png") == "/ws/a.png"


def _make_image(fmt: str, size: tuple[int, int] = (24, 16), *, animated: bool = False) -> bytes:
    buf = BytesIO()
    if animated:
        frame1 = Image.new("RGB", size, (255, 0, 0))
        frame2 = Image.new("RGB", size, (0, 255, 0))
        frame1.save(buf, format=fmt, save_all=True, append_images=[frame2], duration=50, loop=0)
    else:
        Image.new("RGB", size, (10, 20, 30)).save(buf, format=fmt)
    return buf.getvalue()


def test_validate_images_extracts_canonical_type_and_dimensions() -> None:
    for ext, fmt, expected_ct in [
        (".jpg", "JPEG", "image/jpeg"),
        (".JPEG", "JPEG", "image/jpeg"),
        (".png", "PNG", "image/png"),
        (".webp", "WEBP", "image/webp"),
        (".gif", "GIF", "image/gif"),
        (".bmp", "BMP", "image/bmp"),
    ]:
        data = _make_image(fmt, (32, 18))
        result = FileService.validate_file(f"receipt{ext}", data, max_bytes=1024 * 1024)
        assert result.content_type == expected_ct
        assert result.image_width == 32
        assert result.image_height == 18
        assert result.is_animated is False
        assert result.size_bytes == len(data)


def test_validate_animated_gif_sets_is_animated_true() -> None:
    data = _make_image("GIF", (12, 12), animated=True)
    result = FileService.validate_file("anim.gif", data, max_bytes=1024 * 1024)
    assert result.content_type == "image/gif"
    assert result.is_animated is True


def test_validate_avif_container_fallback() -> None:
    avif_bytes = b"\x00\x00\x00\x1cftypavif\x00\x00\x00\x00mif1avif"
    result = FileService.validate_file("photo.avif", avif_bytes, max_bytes=1024)
    assert result.content_type == "image/avif"
    assert result.size_bytes == len(avif_bytes)


def test_validate_documents() -> None:
    pdf = FileService.validate_file("invoice.pdf", b"%PDF-1.7\n1 0 obj\n", max_bytes=1024)
    assert pdf.content_type == "application/pdf"
    assert pdf.image_width is None
    assert pdf.image_height is None

    txt = FileService.validate_file("notes.txt", "Привет мир".encode(), max_bytes=1024)
    assert txt.content_type == "text/plain"

    csv = FileService.validate_file("report.csv", b"a,b\n1,2\n", max_bytes=1024)
    assert csv.content_type == "text/csv"


def test_rejects_empty_and_oversized_files() -> None:
    with pytest.raises(ClientError, match="пустым"):
        FileService.validate_file("a.txt", b"", max_bytes=100)

    with pytest.raises(FileTooLargeError):
        FileService.validate_file("a.txt", b"x" * 101, max_bytes=100)


@pytest.mark.parametrize(
    "filename",
    [
        "installer.exe",
        "lib.dll",
        "run.bat",
        "script.sh",
        "script.ps1",
        "app.apk",
        "page.html",
        "page.htm",
        "vector.svg",
        "code.js",
        "shell.php",
        "main.py",
        "archive.jar",
        "noextension",
        ".hidden",
        "unknown.xyz",
    ],
)
def test_rejects_forbidden_or_unknown_extensions(filename: str) -> None:
    with pytest.raises(ClientError):
        FileService.validate_file(filename, b"plain data", max_bytes=1024)


@pytest.mark.parametrize(
    ("filename", "payload"),
    [
        ("photo.jpg", b"MZ\x90\x00executable"),
        ("doc.pdf", b"\x7fELF\x02\x01\x01\x00"),
        ("notes.txt", b"\xcf\xfa\xed\xfe\x07\x00\x00\x01"),
        ("notes.txt", b"#!/bin/sh\nrm -rf /"),
        ("notes.txt", b"<!DOCTYPE html><html><body>xss</body></html>"),
        ("notes.txt", b"  <svg onload=alert(1)></svg>"),
        ("data.xml", b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"/>'),
        ("notes.txt", b"hello <script>alert(1)</script>"),
        ("notes.txt", b"<?php echo 1; ?>"),
    ],
)
def test_rejects_spoofed_dangerous_signatures(filename: str, payload: bytes) -> None:
    with pytest.raises(ClientError, match="Недопустимое содержимое"):
        FileService.validate_file(filename, payload, max_bytes=1024)


def test_rejects_corrupted_or_mismatched_images_and_pdf() -> None:
    with pytest.raises(ClientError, match="изображения"):
        FileService.validate_file("broken.png", b"not a png at all", max_bytes=1024)

    png_bytes = _make_image("PNG")
    with pytest.raises(ClientError, match="изображения"):
        FileService.validate_file("actually_png.jpg", png_bytes, max_bytes=1024 * 1024)

    with pytest.raises(ClientError, match="PDF"):
        FileService.validate_file("fake.pdf", b"not a pdf", max_bytes=1024)


def test_sanitize_filename_strips_paths_and_unsafe_chars() -> None:
    original, stem, ext = FileService.sanitize_filename("../../etc/Чек магазина #1 (копия).JPG")
    assert original == "Чек магазина #1 (копия).JPG"
    assert ext == ".jpg"
    assert "/" not in stem
    assert ".." not in stem
    assert stem.startswith("Чек_магазина")

    _, win_stem, win_ext = FileService.sanitize_filename(r"C:\Users\me\invoice.PDF")
    assert (win_stem, win_ext) == ("invoice", ".pdf")

    _, fallback_stem, fallback_ext = FileService.sanitize_filename("!!!???.pdf")
    assert (fallback_stem, fallback_ext) == ("file", ".pdf")

    long_name = f"{'a' * 240}.txt"
    _, truncated_stem, _ = FileService.sanitize_filename(long_name)
    assert len(truncated_stem) <= 180
