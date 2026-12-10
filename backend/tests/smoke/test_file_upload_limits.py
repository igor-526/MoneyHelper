from collections.abc import Sequence
from typing import cast
from uuid import uuid4

import pytest
from fastapi import FastAPI
from starlette.formparsers import MultiPartParser
from starlette.types import Message, Scope

from settings import settings
from tests.api.test_transactions import make_client
from tests.fakes import InMemoryFileRepository, InMemoryObjectStorage, InMemoryTransactionFileRepository
from tests.smoke.test_file_attachments import _attach_file_fakes
from utils.file_upload_limit_middleware import MULTIPART_OVERHEAD_BYTES

pytestmark = pytest.mark.smoke
ORIGIN = b"https://app.example.com"
MULTIPART_TYPE = b"multipart/form-data; boundary=upload-test"


async def exchange(
    app: FastAPI,
    path: str,
    chunks: Sequence[bytes],
    *,
    method: str = "POST",
    content_length: bytes | None = None,
) -> tuple[list[Message], int]:
    headers = [(b"content-type", MULTIPART_TYPE), (b"origin", ORIGIN)]
    if content_length is not None:
        headers.append((b"content-length", content_length))
    else:
        headers.append((b"transfer-encoding", b"chunked"))
    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    reads = 0
    messages: list[Message] = []

    async def receive() -> Message:
        nonlocal reads
        assert reads < len(chunks), "Приложение продолжило чтение после конца потока"
        body = chunks[reads]
        reads += 1
        return {"type": "http.request", "body": body, "more_body": reads < len(chunks)}

    async def send(message: Message) -> None:
        messages.append(message)

    await app(scope, receive, send)
    return messages, reads


def assert_error(messages: list[Message], status_code: int) -> None:
    assert messages[0]["type"] == "http.response.start"
    assert messages[0]["status"] == status_code
    headers = dict(messages[0]["headers"])
    assert headers[b"content-type"] == b"application/json"
    assert headers[b"access-control-allow-origin"] == ORIGIN
    assert headers[b"access-control-allow-credentials"] == b"true"
    assert b'"detail"' in messages[1]["body"]


async def test_unauthenticated_chunked_upload_does_not_read_body(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "file_max_bytes", 128)
    client, workspace_id = make_client(authenticated=False)
    messages, reads = await exchange(
        cast(FastAPI, client.app),
        f"/api/workspaces/{workspace_id}/files",
        [b"unused multipart body", b"x" * (128 + MULTIPART_OVERHEAD_BYTES)],
    )
    assert_error(messages, 401)
    assert reads == 0


@pytest.mark.parametrize("content_length", [None, b"1"])
@pytest.mark.parametrize("uuid_format", ["canonical", "compact", "urn", "braced"])
async def test_oversized_chunked_upload_is_rejected_before_parser(
    monkeypatch: pytest.MonkeyPatch, content_length: bytes | None, uuid_format: str
) -> None:
    monkeypatch.setattr(settings, "file_max_bytes", 128)
    client, workspace_id = make_client()
    files = InMemoryFileRepository()
    storage = InMemoryObjectStorage()
    _attach_file_fakes(
        client, files=files, transaction_files=InMemoryTransactionFileRepository(files), storage=storage
    )

    async def unexpected_parse(self: MultiPartParser) -> None:
        pytest.fail("Multipart parser запущен до проверки размера тела")

    monkeypatch.setattr(MultiPartParser, "parse", unexpected_parse)
    workspace_path = {
        "canonical": str(workspace_id),
        "compact": workspace_id.hex,
        "urn": workspace_id.urn,
        "braced": f"{{{workspace_id}}}",
    }[uuid_format]
    messages, reads = await exchange(
        cast(FastAPI, client.app),
        f"/api/workspaces/{workspace_path}/files",
        [b"x" * (128 + MULTIPART_OVERHEAD_BYTES), b"x", b"not read"],
        content_length=content_length,
    )
    assert_error(messages, 413)
    assert reads == 2
    assert files.items == {}
    assert storage.put_calls == []


@pytest.mark.parametrize("content_length", [b"65665", b"9" * 5000])
async def test_content_length_limit_rejects_without_reading(
    monkeypatch: pytest.MonkeyPatch, content_length: bytes
) -> None:
    monkeypatch.setattr(settings, "file_max_bytes", 128)
    client, workspace_id = make_client(authenticated=False)
    messages, reads = await exchange(
        cast(FastAPI, client.app),
        f"/api/workspaces/{workspace_id}/files",
        [b"not read"],
        content_length=content_length,
    )
    assert_error(messages, 413)
    assert reads == 0


async def test_extra_file_parts_and_fields_are_rejected_and_form_data_still_works() -> None:
    client, workspace_id = make_client()
    files = InMemoryFileRepository()
    storage = InMemoryObjectStorage()
    _attach_file_fakes(
        client, files=files, transaction_files=InMemoryTransactionFileRepository(files), storage=storage
    )
    url = f"/api/workspaces/{workspace_id}/files"
    first = ("file", ("first.txt", b"first", "text/plain"))
    extra = ("file", ("second.txt", b"second", "text/plain"))
    assert client.post(url, files=[first, extra]).status_code == 400
    assert client.post(url, files=[first], data={"extra": "not allowed"}).status_code == 400
    assert client.post(url, files={"wrong": ("first.txt", b"first", "text/plain")}).status_code == 400
    assert files.items == {}
    assert storage.put_calls == []

    uploaded = client.post(url, files=[first], headers={"Origin": ORIGIN.decode()})
    assert uploaded.status_code == 201
    assert uploaded.json()["filename"] == "first.txt"
    assert uploaded.headers["access-control-allow-origin"] == ORIGIN.decode()
    assert len(files.items) == len(storage.put_calls) == 1


async def test_file_limit_remains_stricter_than_body_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "file_max_bytes", 128)
    client, workspace_id = make_client()
    files = InMemoryFileRepository()
    storage = InMemoryObjectStorage()
    _attach_file_fakes(
        client, files=files, transaction_files=InMemoryTransactionFileRepository(files), storage=storage
    )
    url = f"/api/workspaces/{workspace_id}/files"
    assert client.post(url, files={"file": ("exact.txt", b"x" * 128, "text/plain")}).status_code == 201
    assert client.post(url, files={"file": ("large.txt", b"x" * 129, "text/plain")}).status_code == 413
    assert len(files.items) == len(storage.put_calls) == 1


@pytest.mark.parametrize(
    ("method", "path_suffix"),
    [("PUT", "/files"), ("POST", "/files/extra"), ("POST", "/topups")],
)
async def test_body_limit_only_applies_to_exact_upload_route(
    monkeypatch: pytest.MonkeyPatch, method: str, path_suffix: str
) -> None:
    monkeypatch.setattr(settings, "file_max_bytes", 128)
    client, workspace_id = make_client(authenticated=False)
    messages, _ = await exchange(
        cast(FastAPI, client.app),
        f"/api/workspaces/{workspace_id}{path_suffix}",
        [b"{}"],
        method=method,
        content_length=b"9999999999",
    )
    assert messages[0]["status"] != 413


@pytest.mark.parametrize("authenticated", [True, False])
async def test_malformed_workspace_id_does_not_read_body(authenticated: bool) -> None:
    client, _ = make_client(authenticated=authenticated)
    files = InMemoryFileRepository()
    _attach_file_fakes(
        client,
        files=files,
        transaction_files=InMemoryTransactionFileRepository(files),
        storage=InMemoryObjectStorage(),
    )
    messages, reads = await exchange(cast(FastAPI, client.app), "/api/workspaces/not-a-uuid/files", [b"not read"])
    assert_error(messages, 400 if authenticated else 401)
    assert reads == 0


async def test_trailing_slash_upload_has_content_length_precheck(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "file_max_bytes", 128)
    client, workspace_id = make_client(authenticated=False)
    messages, reads = await exchange(
        cast(FastAPI, client.app),
        f"/api/workspaces/{workspace_id}/files/",
        [b"not read"],
        content_length=b"65665",
    )
    assert_error(messages, 413)
    assert reads == 0


async def test_foreign_workspace_is_rejected_without_reading_body() -> None:
    client, _ = make_client()
    messages, reads = await exchange(cast(FastAPI, client.app), f"/api/workspaces/{uuid4()}/files", [b"not read"])
    assert_error(messages, 404)
    assert reads == 0
