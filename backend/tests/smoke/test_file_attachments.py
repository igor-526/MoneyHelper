from io import BytesIO
from typing import cast
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from core.entities import CategoryType
from depends.file import (
    get_file_max_bytes,
    get_file_name_reader,
    get_file_reader,
    get_file_url_builder,
    get_file_writer,
    get_object_storage,
    get_transaction_file_repository,
)
from settings import settings
from tests.api.test_transactions import (
    make_category,
    make_client,
    make_environment,
    transaction_payload,
)
from tests.fakes import (
    FakeFileUrlBuilder,
    InMemoryFileRepository,
    InMemoryObjectStorage,
    InMemoryTransactionFileRepository,
)

pytestmark = pytest.mark.smoke


def _jpeg_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (20, 15), (120, 40, 10)).save(buf, format="JPEG")
    return buf.getvalue()


def _attach_file_fakes(
    client: TestClient,
    *,
    files: InMemoryFileRepository,
    transaction_files: InMemoryTransactionFileRepository,
    storage: InMemoryObjectStorage,
    url_builder: FakeFileUrlBuilder | None = None,
    max_bytes: int | None = None,
) -> None:
    app = cast(FastAPI, client.app)
    builder = url_builder if url_builder is not None else FakeFileUrlBuilder("http://localhost:9000/moneyhelper")
    app.dependency_overrides[get_file_reader] = lambda: files
    app.dependency_overrides[get_file_name_reader] = lambda: files
    app.dependency_overrides[get_file_writer] = lambda: files
    app.dependency_overrides[get_transaction_file_repository] = lambda: transaction_files
    app.dependency_overrides[get_file_url_builder] = lambda: builder
    app.dependency_overrides[get_object_storage] = lambda: storage
    if max_bytes is not None:
        app.dependency_overrides[get_file_max_bytes] = lambda: max_bytes


async def test_upload_files_validation_limits_and_isolation(monkeypatch: pytest.MonkeyPatch) -> None:
    workspace_id = uuid4()
    wallets, categories, currencies, _, _, rub = await make_environment(workspace_id)
    files = InMemoryFileRepository()
    tx_files = InMemoryTransactionFileRepository(files)
    storage = InMemoryObjectStorage()
    client, workspace_id = make_client(
        wallets=wallets,
        categories=categories,
        currencies=currencies,
        files=files,
        transaction_files=tx_files,
        workspace_id=workspace_id,
        workspace_currency_id=rub.id,
    )
    _attach_file_fakes(client, files=files, transaction_files=tx_files, storage=storage, max_bytes=4096)
    url = f"/api/workspaces/{workspace_id}/files"
    jpeg = _jpeg_bytes()

    r1 = client.post(url, files={"file": ("receipt.jpg", jpeg, "application/octet-stream")})
    assert r1.status_code == 201
    body1 = r1.json()
    assert body1["filename"] == "receipt.jpg"
    assert body1["content_type"] == "image/jpeg"
    assert body1["is_image"] is True
    assert body1["size_bytes"] == len(jpeg)
    assert body1["url"].endswith(f"/{workspace_id}/receipt.jpg")

    r2 = client.post(url, files={"file": ("receipt.jpg", jpeg, "image/jpeg")})
    assert r2.status_code == 201
    assert r2.json()["filename"] == "receipt_1.jpg"

    pdf = client.post(url, files={"file": ("invoice.pdf", b"%PDF-1.7\n1 0 obj", "application/pdf")})
    assert pdf.status_code == 201
    assert pdf.json()["content_type"] == "application/pdf"
    assert pdf.json()["is_image"] is False

    assert client.post(url, files={"file": ("empty.txt", b"", "text/plain")}).status_code == 400
    assert client.post(url, files={"file": ("evil.exe", b"MZ\x90\x00", "application/octet-stream")}).status_code == 400
    assert client.post(url, files={"file": ("xss.svg", b"<svg></svg>", "image/svg+xml")}).status_code == 400
    assert client.post(url, files={"file": ("fake.jpg", b"MZ\x90\x00", "image/jpeg")}).status_code == 400
    assert client.post(url, files={"file": ("broken.png", b"notpng", "image/png")}).status_code == 400
    assert client.post(url, files={"file": ("huge.txt", b"a" * 5000, "text/plain")}).status_code == 413

    foreign_url = f"/api/workspaces/{uuid4()}/files"
    assert client.post(foreign_url, files={"file": ("receipt.jpg", jpeg, "image/jpeg")}).status_code == 404

    evil_origin = client.post(
        url,
        files={"file": ("receipt.jpg", jpeg, "image/jpeg")},
        headers={"Origin": "https://evil.example.com"},
    )
    assert evil_origin.status_code == 403

    storage.fail_put = True
    assert client.post(url, files={"file": ("fail.pdf", b"%PDF-1.7\n", "application/pdf")}).status_code == 502
    storage.fail_put = False

    del cast(FastAPI, client.app).dependency_overrides[get_object_storage]
    monkeypatch.setattr(settings, "s3_bucket", "")
    unavailable = client.post(url, files={"file": ("off.pdf", b"%PDF-1.7\n", "application/pdf")})
    assert unavailable.status_code == 503
    assert "не настроено" in unavailable.json()["detail"]

    unauth_client, unauth_ws = make_client(authenticated=False)
    unauth_response = unauth_client.post(
        f"/api/workspaces/{unauth_ws}/files",
        files={"file": ("a.pdf", b"%PDF-1.7\n", "application/pdf")},
    )
    assert unauth_response.status_code == 401


async def test_transactions_and_topups_file_attachments_lifecycle() -> None:
    workspace_id = uuid4()
    wallets, categories, currencies, rub_wallet, expense_cat, rub = await make_environment(workspace_id)
    income_cat = await make_category(categories, workspace_id, CategoryType.INCOME)
    files = InMemoryFileRepository()
    tx_files = InMemoryTransactionFileRepository(files)
    storage = InMemoryObjectStorage()
    client, workspace_id = make_client(
        wallets=wallets,
        categories=categories,
        currencies=currencies,
        files=files,
        transaction_files=tx_files,
        workspace_id=workspace_id,
        workspace_currency_id=rub.id,
    )
    _attach_file_fakes(client, files=files, transaction_files=tx_files, storage=storage)
    root = f"/api/workspaces/{workspace_id}"

    upload1 = client.post(f"{root}/files", files={"file": ("check.jpg", _jpeg_bytes(), "image/jpeg")})
    upload2 = client.post(f"{root}/files", files={"file": ("act.pdf", b"%PDF-1.7\nbody", "application/pdf")})
    assert upload1.status_code == upload2.status_code == 201
    f1, f2 = upload1.json()["id"], upload2.json()["id"]

    payload = transaction_payload(wallet_id=rub_wallet.id, category_id=expense_cat.id, amount="120")
    assert client.post(f"{root}/transactions", json={**payload, "file_ids": [str(uuid4())]}).status_code == 404

    created = client.post(f"{root}/transactions", json={**payload, "file_ids": [f1, f2]})
    assert created.status_code == 201
    assert [item["id"] for item in created.json()["files"]] == [f1, f2]
    tx_id = created.json()["id"]

    fetched = client.get(f"{root}/transactions/{tx_id}")
    assert fetched.status_code == 200
    assert [item["id"] for item in fetched.json()["files"]] == [f1, f2]

    listed = client.get(f"{root}/transactions")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["items"][0]["files"]] == [f1, f2]

    updated = client.put(f"{root}/transactions/{tx_id}", json={**payload, "file_ids": [f2]})
    assert updated.status_code == 200
    assert [item["id"] for item in updated.json()["files"]] == [f2]

    cleared = client.put(f"{root}/transactions/{tx_id}", json={**payload, "file_ids": []})
    assert cleared.status_code == 200
    assert cleared.json()["files"] == []
    assert UUID(f1) in files.items and UUID(f2) in files.items

    topup_payload = {
        "wallet_id": str(rub_wallet.id),
        "category_id": str(income_cat.id),
        "legs": [{"currency_id": str(rub.id), "amount": "500"}],
        "file_ids": [f2, f1],
    }
    assert client.post(f"{root}/topups", json={**topup_payload, "file_ids": [str(uuid4())]}).status_code == 404
    topup = client.post(f"{root}/topups", json=topup_payload)
    assert topup.status_code == 201
    assert [item["id"] for item in topup.json()["files"]] == [f2, f1]
    topup_id = topup.json()["id"]

    assert [item["id"] for item in client.get(f"{root}/topups/{topup_id}").json()["files"]] == [f2, f1]
    assert [item["id"] for item in client.get(f"{root}/topups").json()["items"][0]["files"]] == [f2, f1]

    topup_updated = client.put(f"{root}/topups/{topup_id}", json={**topup_payload, "file_ids": []})
    assert topup_updated.status_code == 200
    assert topup_updated.json()["files"] == []
    assert len(storage.objects) == 2
