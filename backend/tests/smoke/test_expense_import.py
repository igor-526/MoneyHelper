from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import cast
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response
from pydantic import SecretStr

from core.entities import CategoryType, Currency, ExpensePreviewJobError, ExpensePreviewJobStatus, StoredFile
from core.exceptions import ConflictError, NotFoundError
from core.schemas import (
    ExpensePreviewJobInput,
    ExpensePreviewJobResult,
    ExpensePreviewLimits,
    ExtractedPosition,
    ExtractedReceipt,
    LockedWalletSettings,
)
from core.schemas.api import (
    ExpensePreviewBlock,
    ExpensePreviewItem,
    ExpensePreviewJobState,
    ExpensePreviewOut,
)
from core.services import (
    ExpenseEquivalentService,
    ExpensePositionService,
    ExpensePreviewConfirmationService,
    ExpensePreviewJobService,
    MoneyValidationService,
    OperationBatchService,
    OperationKindService,
    ReceiptPreviewService,
    TransactionFilesService,
    TransactionService,
)
from depends.auth import get_current_user
from depends.services import (
    get_expense_preview_confirmation_service,
    get_expense_preview_job_service,
)
from depends.utils import (
    get_expense_preview_limits,
    is_expense_preview_enabled,
    is_qr_enabled,
)
from settings import settings
from tests.api.test_transactions import make_category, make_client, make_currency, make_environment, transactions_url
from tests.fakes import (
    FakeS3UrlBuilder,
    InMemoryExpensePositionRepository,
    InMemoryFileRepository,
    InMemoryTransactionFileRepository,
    InMemoryTransactionRepository,
    InMemoryWorkspaceRepository,
)

pytestmark = pytest.mark.smoke


class PreviewJobs:
    def __init__(self, currency: str) -> None:
        self.currency = currency
        self.keys: dict[tuple[UUID, UUID, UUID], tuple[UUID, str]] = {}
        self.owners: dict[UUID, tuple[UUID, UUID]] = {}
        self.records: dict[UUID, ExpensePreviewJobInput] = {}
        self.created_at: dict[UUID, datetime] = {}
        self.job_files: dict[UUID, list[UUID]] = {}
        self.results: dict[UUID, ExpensePreviewJobResult] = {}
        self.confirmed: dict[UUID, tuple[UUID, str, list[UUID]]] = {}
        self.refines: list[tuple[UUID, str]] = []
        self.errors: dict[UUID, ExpensePreviewJobError] = {}
        self.refine_errors: dict[UUID, ExpensePreviewJobError] = {}

    async def find_existing(self, workspace_id: UUID, user_id: UUID, key: UUID, fingerprint: str) -> UUID | None:
        existing = self.keys.get((workspace_id, user_id, key))
        if existing is None:
            return None
        job_id, stored = existing
        if stored != fingerprint:
            raise ConflictError("Конфликт ключа")
        return job_id

    async def enqueue(
        self,
        *,
        job_id: UUID,
        workspace_id: UUID,
        user_id: UUID,
        key: UUID,
        fingerprint: str,
        data: ExpensePreviewJobInput,
        now: datetime,
    ) -> UUID:
        self.keys[(workspace_id, user_id, key)] = (job_id, fingerprint)
        self.owners[job_id] = (workspace_id, user_id)
        self.records[job_id] = data
        self.created_at[job_id] = now
        self.job_files[job_id] = [file_ref.file_id for file_ref in data.files]
        return job_id

    def check_owner(self, workspace_id: UUID, user_id: UUID, job_id: UUID) -> None:
        if self.owners.get(job_id) != (workspace_id, user_id):
            raise NotFoundError("Задание не найдено")

    async def read_state(self, workspace_id: UUID, user_id: UUID, job_id: UUID) -> ExpensePreviewJobState:
        self.check_owner(workspace_id, user_id, job_id)
        status = ExpensePreviewJobStatus.SUCCEEDED if job_id in self.results else ExpensePreviewJobStatus.QUEUED
        record = self.records[job_id]
        request = record.request
        error = self.errors.get(job_id)
        return ExpensePreviewJobState(
            job_id=job_id,
            status=ExpensePreviewJobStatus.FAILED if error else status,
            job_type="qr" if record.qrraw else "photo",
            error_code=error,
            created_at=self.created_at[job_id],
            wallet_id=request.wallet_id,
            wallet_amount=request.wallet_amount,
            comment=request.comment,
            refine_error_code=self.refine_errors.get(job_id),
        )

    async def retry(
        self, workspace_id: UUID, user_id: UUID, job_id: UUID, now: datetime, *, qr_enabled: bool, llm_enabled: bool
    ) -> None:
        self.check_owner(workspace_id, user_id, job_id)
        if not self.records[job_id].qrraw or self.errors.get(job_id) != ExpensePreviewJobError.QR_PENDING:
            raise ConflictError("Задание нельзя повторить")
        if not qr_enabled:
            raise NotFoundError("Новый запуск отключён")
        del self.errors[job_id]

    async def begin_refine(self, workspace_id: UUID, user_id: UUID, job_id: UUID, comment: str, now: datetime) -> None:
        self.check_owner(workspace_id, user_id, job_id)
        if job_id not in self.results:
            raise ConflictError("Результат нельзя доработать")
        self.refines.append((job_id, comment))
        del self.results[job_id]

    async def read_result(self, workspace_id: UUID, user_id: UUID, job_id: UUID) -> ExpensePreviewOut:
        await self.read_state(workspace_id, user_id, job_id)
        if job_id not in self.results:
            raise ConflictError("Результат недоступен")
        return self.results[job_id]

    async def list_jobs(
        self, workspace_id: UUID, user_id: UUID, limit: int, offset: int
    ) -> tuple[list[ExpensePreviewJobState], int]:
        matching = [
            job for job, owner in self.owners.items() if owner == (workspace_id, user_id) and job not in self.confirmed
        ]
        return [await self.read_state(workspace_id, user_id, job) for job in matching[offset : offset + limit]], len(
            matching
        )

    async def remove(self, workspace_id: UUID, user_id: UUID, job_id: UUID) -> None:
        self.check_owner(workspace_id, user_id, job_id)
        if job_id in self.confirmed:
            raise ConflictError("Задание уже подтверждено")
        self.owners.pop(job_id)
        self.records.pop(job_id)
        self.created_at.pop(job_id)
        self.job_files.pop(job_id, None)
        self.results.pop(job_id, None)
        self.keys = {k: v for k, v in self.keys.items() if v[0] != job_id}

    async def lock_wallet_settings(
        self, workspace_id: UUID, wallet_id: UUID, *, lock_workspace: bool
    ) -> LockedWalletSettings:
        return LockedWalletSettings(
            currency=self.currency, workspace_currency=self.currency, auto_topup_category_id=None
        )

    async def lock_confirmation(
        self, workspace_id: UUID, user_id: UUID, job_id: UUID
    ) -> tuple[ExpensePreviewJobResult | None, UUID | None, str | None, list[UUID] | None]:
        self.check_owner(workspace_id, user_id, job_id)
        previous = self.confirmed.get(job_id)
        if previous is None:
            return self.results.get(job_id), None, None, None
        return self.results.get(job_id), *previous

    async def list_file_ids(self, job_id: UUID) -> list[UUID]:
        return list(self.job_files.get(job_id, ()))

    async def mark_confirmed(
        self, job_id: UUID, key: UUID, fingerprint: str, expense_ids: list[UUID], confirmed_at: datetime
    ) -> None:
        self.confirmed[job_id] = key, fingerprint, expense_ids
        self.job_files.pop(job_id, None)


@dataclass
class Scenario:
    client: TestClient
    path: str
    workspace_id: UUID
    wallet_id: UUID
    category: UUID
    income_category: UUID
    jobs: PreviewJobs
    files: InMemoryFileRepository
    transaction_files: InMemoryTransactionFileRepository

    def seed_file(
        self,
        *,
        workspace_id: UUID | None = None,
        filename: str = "receipt.png",
        content_type: str = "image/png",
        size_bytes: int = 128,
        image_width: int | None = 10,
        image_height: int | None = 10,
        is_animated: bool | None = False,
    ) -> UUID:
        ws = workspace_id if workspace_id is not None else self.workspace_id
        file_id = uuid4()
        unique_name = f"{file_id.hex[:8]}_{filename}"
        self.files.seed(
            StoredFile(
                id=file_id,
                workspace_id=ws,
                original_filename=filename,
                stored_filename=unique_name,
                storage_key=f"{ws}/{unique_name}",
                content_type=content_type,
                size_bytes=size_bytes,
                image_width=image_width,
                image_height=image_height,
                is_animated=is_animated,
                created_at=datetime.now(UTC),
            )
        )
        return file_id

    def submit(self, body: dict | None = None, key: UUID | None = None) -> Response:
        return self.client.post(
            f"{self.path}/ai/preview",
            json=body or self.preview_input(),
            headers={"Idempotency-Key": str(key or uuid4())},
        )

    @property
    def app(self) -> FastAPI:
        return cast(FastAPI, self.client.app)

    def preview_input(self, count: int = 1) -> dict:
        return {
            "wallet_id": str(self.wallet_id),
            "file_ids": [str(self.seed_file(filename=f"receipt_{idx}.png")) for idx in range(count)],
            "wallet_amount": "12",
        }

    def result(self, job_id: UUID) -> None:
        request = self.jobs.records[job_id].request
        self.jobs.results[job_id] = ExpensePreviewJobResult(
            wallet_id=self.wallet_id,
            wallet_amount=request.wallet_amount,
            currency=self.jobs.currency,
            blocks=[
                ExpensePreviewBlock(
                    id="1",
                    occurred_at=None,
                    currency="VND",
                    receipt_total=Decimal(100000),
                    items=[ExpensePreviewItem(category_id=self.category, amount=Decimal(12))],
                    needs_wallet_amount=False,
                ),
            ],
            warnings=[],
        )


@pytest.fixture
async def scenario() -> Scenario:
    return await _make_scenario(auto_topup=False)


async def _make_scenario(*, auto_topup: bool, wallet_code: str = "RUB") -> Scenario:
    workspace_id, user_id = uuid4(), uuid4()
    wallets, categories, currencies, wallet, category, currency = await make_environment(workspace_id)
    income = await make_category(categories, workspace_id, CategoryType.INCOME)
    transactions = InMemoryTransactionRepository(categories)
    workspaces = InMemoryWorkspaceRepository()
    if wallet_code != currency.code:
        currency = await make_currency(currencies, wallet_code)
        wallet = await wallets.add(wallet.model_copy(update={"currency_id": currency.id}))
    workspace_currency = currency
    if auto_topup:
        workspace_currency = Currency(code="VND", name="Донг", decimal_places=0)
        await currencies.upsert_many([workspace_currency])
        await wallets.add(wallet.model_copy(update={"auto_topup_category_id": income.id}))
    files = InMemoryFileRepository()
    transaction_files = InMemoryTransactionFileRepository(files)
    positions = InMemoryExpensePositionRepository(transactions)
    url_builder = FakeS3UrlBuilder()
    client, _ = make_client(
        wallets=wallets,
        categories=categories,
        currencies=currencies,
        workspaces=workspaces,
        transactions=transactions,
        files=files,
        positions=positions,
        transaction_files=transaction_files,
        url_builder=url_builder,
        user_id=user_id,
        workspace_id=workspace_id,
        workspace_currency_id=workspace_currency.id,
    )
    service = TransactionService(
        transactions,
        wallets,
        categories,
        currencies,
        workspaces,
        batch=OperationBatchService(
            transactions, categories, OperationKindService(transactions, categories), CategoryType.EXPENSE
        ),
        kinds=OperationKindService(transactions, categories),
        money=MoneyValidationService(currencies),
        files=TransactionFilesService(files, transaction_files, url_builder),
        positions=ExpensePositionService(positions),
        equivalent=ExpenseEquivalentService(transactions),
    )
    jobs = PreviewJobs(currency.code)
    cast(FastAPI, client.app).dependency_overrides.update(
        {
            is_expense_preview_enabled: lambda: True,
            is_qr_enabled: lambda: False,
            get_expense_preview_job_service: lambda: ExpensePreviewJobService(jobs, files),
            get_expense_preview_confirmation_service: lambda: ExpensePreviewConfirmationService(jobs, service),
        }
    )
    return Scenario(
        client,
        transactions_url(workspace_id),
        workspace_id,
        wallet.id,
        category.id,
        income.id,
        jobs,
        files,
        transaction_files,
    )


def test_queue_reads_result_and_confirms_atomically(scenario: Scenario) -> None:
    client, path = scenario.client, scenario.path
    assert client.get(f"{path}/ai/capability").json() == {"enabled": True, "qr_enabled": False}
    request = scenario.preview_input(count=3)
    key = uuid4()
    response = scenario.submit(request, key)
    assert response.status_code == 202
    assert scenario.submit(request, key).json() == response.json()
    assert scenario.submit({**request, "wallet_amount": "11"}, key).status_code == 409
    job_id = UUID(response.json()["job_id"])
    status_url = f"{path}/ai/jobs/{job_id}"
    queued = client.get(status_url)
    assert queued.json()["status"] == "queued"
    assert queued.headers["Cache-Control"] == "no-store"
    listing = client.get(f"{path}/ai/jobs?limit=1")
    assert listing.json()["items"] == [queued.json()]
    assert listing.headers["Cache-Control"] == "no-store"
    assert client.get(f"{status_url}/result").status_code == 409
    assert job_id not in scenario.jobs.results
    scenario.result(job_id)
    assert client.get(status_url).json()["status"] == "succeeded"
    ready = client.get(f"{status_url}/result")
    assert ready.headers["Cache-Control"] == "no-store"
    assert ready.json()["blocks"][0]["occurred_at"] is None
    assert client.get(path).json()["total"] == 0

    positions = [
        {"name": "Чай", "quantity": "2", "unit": None, "amount": "5"},
        {"name": "Печенье", "quantity": "0.35", "unit": "кг", "amount": "9"},
    ]
    item = {"category_id": str(scenario.category), "amount": "12", "comment": "Правка", "positions": positions}
    block = {"id": "1", "occurred_at": "2026-12-07", "wallet_amount": "12", "items": [item]}
    body = {"blocks": [block]}
    headers = {"Idempotency-Key": str(uuid4())}
    invalid = {"blocks": [{**block, "items": [{**item, "amount": "11"}]}]}
    assert client.post(f"{status_url}/confirm", json=invalid, headers=headers).status_code == 400
    saved = client.post(f"{status_url}/confirm", json=body, headers=headers)
    retry = client.post(f"{status_url}/confirm", json=body, headers=headers)
    assert saved.status_code == retry.status_code == 201
    assert saved.json() == retry.json()
    listed = client.get(path).json()
    assert listed["total"] == 1
    assert [{k: v for k, v in row.items() if k != "id"} for row in listed["items"][0]["positions"]] == positions
    reordered = {"blocks": [{**block, "items": [{**item, "positions": positions[::-1]}]}]}
    assert client.post(f"{status_url}/confirm", json=reordered, headers=headers).status_code == 409
    assert [f["id"] for f in listed["items"][0]["files"]] == request["file_ids"]
    assert scenario.jobs.job_files.get(job_id) is None
    assert client.get(f"{path}/ai/jobs").json()["total"] == 0
    assert client.post(f"{status_url}/confirm", json=invalid, headers=headers).status_code == 409


def test_delete_and_isolation(scenario: Scenario) -> None:
    response = scenario.submit()
    job_id = UUID(response.json()["job_id"])
    url = f"{scenario.path}/ai/jobs/{job_id}"
    overrides = scenario.app.dependency_overrides
    original = overrides[get_current_user]
    overrides[get_current_user] = uuid4
    assert scenario.client.get(url).status_code == 404
    assert scenario.client.get(f"{url}/result").status_code == 404
    assert scenario.client.get(f"{scenario.path}/ai/jobs").status_code == 404
    assert scenario.client.delete(url).status_code == 404
    overrides.pop(get_current_user)
    assert scenario.client.get(url).status_code == 401
    assert scenario.client.get(f"{scenario.path}/ai/jobs").status_code == 401
    overrides[get_current_user] = original
    assert scenario.client.get(f"{scenario.path}/ai/jobs/{uuid4()}").status_code == 404
    assert scenario.client.delete(url).status_code == 204
    assert scenario.client.get(url).status_code == 404
    assert scenario.client.get(f"{scenario.path}/ai/jobs").json()["total"] == 0


def test_preview_rejects_invalid_input(scenario: Scenario) -> None:
    request = scenario.preview_input()
    four_files = [str(scenario.seed_file(filename=f"extra_{i}.png")) for i in range(4)]
    assert scenario.submit({**request, "file_ids": []}).status_code == 400
    assert scenario.submit({**request, "file_ids": four_files}).status_code == 400
    assert scenario.submit({**request, "prompt": "лишнее поле"}).status_code == 400
    assert scenario.submit({**request, "file_ids": request["file_ids"] * 2}).status_code == 400
    assert scenario.submit({**request, "file_ids": [str(uuid4())]}).status_code == 404
    foreign_file = scenario.seed_file(workspace_id=uuid4(), filename="foreign.png")
    assert scenario.submit({**request, "file_ids": [str(foreign_file)]}).status_code == 404
    pdf_file = scenario.seed_file(
        filename="invoice.pdf", content_type="application/pdf", image_width=None, image_height=None, is_animated=None
    )
    assert scenario.submit({**request, "file_ids": [str(pdf_file)]}).status_code == 400
    animated = scenario.seed_file(filename="anim.webp", content_type="image/webp", is_animated=True)
    assert scenario.submit({**request, "file_ids": [str(animated)]}).status_code == 400
    assert scenario.submit({**request, "wallet_amount": "1.2345"}).status_code == 400
    assert scenario.submit({**request, "category_ids": [str(uuid4())]}).status_code == 404
    assert scenario.submit({**request, "category_ids": [str(scenario.income_category)]}).status_code == 400

    scenario.app.dependency_overrides[get_expense_preview_limits] = lambda: ExpensePreviewLimits(
        body_bytes=1000, image_bytes=100, image_pixels=50
    )
    oversized_bytes = scenario.seed_file(filename="big.png", size_bytes=200, image_width=5, image_height=5)
    assert scenario.submit({**request, "file_ids": [str(oversized_bytes)]}).status_code == 413
    oversized_pixels = scenario.seed_file(filename="hd.png", size_bytes=50, image_width=10, image_height=10)
    assert scenario.submit({**request, "file_ids": [str(oversized_pixels)]}).status_code == 413


def test_preview_capability_requires_provider_key_and_s3(scenario: Scenario, monkeypatch: pytest.MonkeyPatch) -> None:
    del scenario.app.dependency_overrides[is_expense_preview_enabled]
    del scenario.app.dependency_overrides[is_qr_enabled]
    monkeypatch.setattr(settings, "proverkacheka_api_key", SecretStr(""))
    monkeypatch.setattr(settings, "ai_expense_api_key", SecretStr(" "))
    monkeypatch.setattr(settings, "s3_endpoint_url", "http://minio:9000")
    monkeypatch.setattr(settings, "s3_bucket", "moneyhelper")
    monkeypatch.setattr(settings, "s3_access_key_id", SecretStr("minioadmin"))
    monkeypatch.setattr(settings, "s3_secret_access_key", SecretStr("minioadmin"))
    monkeypatch.setattr(settings, "s3_public_base_url", "http://localhost:9000/moneyhelper")
    assert scenario.client.get(f"{scenario.path}/ai/capability").json() == {"enabled": False, "qr_enabled": False}
    assert scenario.submit().status_code == 404

    monkeypatch.setattr(settings, "ai_expense_api_key", SecretStr("fixture-key"))
    assert scenario.client.get(f"{scenario.path}/ai/capability").json() == {"enabled": True, "qr_enabled": False}

    monkeypatch.setattr(settings, "s3_bucket", "")
    assert scenario.client.get(f"{scenario.path}/ai/capability").json() == {"enabled": False, "qr_enabled": False}
    assert scenario.submit().status_code == 404
    monkeypatch.setattr(settings, "proverkacheka_api_key", SecretStr("fixture-key"))
    assert scenario.client.get(f"{scenario.path}/ai/capability").json() == {"enabled": False, "qr_enabled": True}


def test_topup_request_requires_charge_and_configured_wallet(scenario: Scenario) -> None:
    request = scenario.preview_input()
    missing_charge = scenario.submit({**request, "wallet_amount": None, "auto_topup_amount": "30"})
    assert missing_charge.status_code == 400
    assert "укажите сумму списания" in missing_charge.json()["detail"]

    unconfigured = scenario.submit({**request, "auto_topup_amount": "30"})
    assert unconfigured.status_code == 400
    assert "не настроено автопополнение" in unconfigured.json()["detail"]
    assert scenario.jobs.records == {}


async def test_topup_request_checks_workspace_currency_precision() -> None:
    scenario = await _make_scenario(auto_topup=True)
    request = scenario.preview_input()
    invalid = scenario.submit({**request, "auto_topup_amount": "1000.01"})
    assert invalid.status_code == 400
    assert "точности основной валюты" in invalid.json()["detail"]
    valid = scenario.submit({**request, "auto_topup_amount": "1000"})
    assert valid.status_code == 202
    job_id = UUID(valid.json()["job_id"])
    assert scenario.jobs.records[job_id].request.auto_topup_amount == Decimal(1000)


def test_comment_is_stored_and_refine_requires_ready_result(scenario: Scenario) -> None:
    client, path = scenario.client, scenario.path
    request = {**scenario.preview_input(), "comment": "  молоко в еду  "}
    job_id = UUID(scenario.submit(request).json()["job_id"])
    status_url = f"{path}/ai/jobs/{job_id}"
    assert client.get(status_url).json()["comment"] == "молоко в еду"
    assert client.get(status_url).json()["refine_error_code"] is None
    refine_url = f"{status_url}/refine"
    assert client.post(refine_url, json={"comment": "Исправь"}).status_code == 409
    scenario.result(job_id)
    assert client.post(refine_url, json={"comment": "   "}).status_code == 400
    assert client.post(refine_url, json={"comment": "Молоко в еду"}).status_code == 202
    assert scenario.jobs.refines == [(job_id, "Молоко в еду")]
    assert client.post(f"{path}/ai/jobs/{uuid4()}/refine", json={"comment": "Исправь"}).status_code == 404


_QR = "t=20261207T1234&s=50&fn=1234567890123456&i=001&fp=02&n=1"


def test_qr_validate_is_local_and_requires_workspace(scenario: Scenario) -> None:
    client = scenario.client
    url = f"{scenario.path}/ai/qr/validate"
    response = client.post(url, json={"qrraw": _QR})
    assert response.status_code == 200
    assert response.json() == {
        "receipt_at": "2026-12-07T12:34:00",
        "receipt_total": "50.00",
        "currency": "RUB",
        "fn": "1234567890123456",
        "i": "001",
        "fp": "02",
        "n": 1,
    }
    assert client.post(url, json={"qrraw": "invalid"}).status_code == 400
    error = client.post(url, json={"qrraw": _QR, "extra": _QR})
    assert error.status_code == 400
    assert _QR not in error.text
    assert client.post(url.replace(str(scenario.workspace_id), str(uuid4())), json={"qrraw": _QR}).status_code == 404
    del scenario.app.dependency_overrides[get_current_user]
    assert client.post(url, json={"qrraw": _QR}).status_code == 401
    assert not scenario.jobs.records


@pytest.mark.parametrize(("currency", "payment"), [("RUB", "50.00"), ("CNY", "12.37")])
async def test_qr_preview_retry_and_confirmation(currency: str, payment: str) -> None:
    scenario = await _make_scenario(auto_topup=False, wallet_code=currency)
    client, path = scenario.client, scenario.path
    job_url = f"{path}/ai/qr/preview"
    scenario.app.dependency_overrides[is_qr_enabled] = lambda: True

    key = uuid4()
    headers = {"Idempotency-Key": str(key)}
    body = {"qrraw": _QR, "wallet_id": str(scenario.wallet_id)}
    assert client.post(job_url, json={**body, "wallet_amount": None}, headers=headers).status_code == 400
    if currency == "RUB":
        assert client.post(job_url, json={**body, "wallet_amount": payment}, headers=headers).status_code == 400
    else:
        assert client.post(job_url, json=body, headers=headers).status_code == 400
        assert client.post(job_url, json={**body, "wallet_amount": "12.371"}, headers=headers).status_code == 400
        body["wallet_amount"] = payment
    assert client.post(job_url, json={**body, "wallet_id": str(uuid4())}, headers=headers).status_code == 404
    started = client.post(job_url, json=body, headers=headers)
    assert started.status_code == 202
    job_id = UUID(started.json()["job_id"])
    normalized = "&".join(reversed(_QR.replace("s=50", "s=50.00").split("&")))
    assert client.post(job_url, json={**body, "qrraw": normalized}, headers=headers).json() == started.json()
    assert client.post(job_url, json={**body, "comment": "другой"}, headers=headers).status_code == 409
    assert scenario.submit(key=key).status_code == 409
    assert scenario.jobs.job_files[job_id] == []

    status_url = f"{path}/ai/jobs/{job_id}"
    retry_url = f"{status_url}/retry"
    assert client.get(status_url).json()["job_type"] == "qr"
    assert client.post(retry_url).status_code == 409
    scenario.jobs.errors[job_id] = ExpensePreviewJobError.QR_PENDING
    user = scenario.app.dependency_overrides.pop(get_current_user)
    assert client.post(retry_url).status_code == 401
    assert client.post(job_url, json=body, headers=headers).status_code == 401
    scenario.app.dependency_overrides[get_current_user] = uuid4
    assert client.post(retry_url).status_code == 404
    scenario.app.dependency_overrides[get_current_user] = user
    retried = client.post(retry_url)
    assert retried.status_code == 202
    assert retried.json() == started.json()

    receipt = ExtractedReceipt(
        currency="RUB",
        occurred_at=date(2026, 12, 7),
        total=Decimal("50.00"),
        positions=[
            ExtractedPosition(
                name="Чай", amount=Decimal("50.00"), quantity="0.5", fiscal_quantity=Decimal("0.5"), fiscal_unit="кг"
            )
        ],
    )
    scenario.jobs.results[job_id] = ReceiptPreviewService().build(scenario.jobs.records[job_id], [receipt])
    response = client.get(f"{status_url}/result")
    result = response.json()
    assert result["currency"] == currency
    assert Decimal(result["wallet_amount"]) == Decimal(payment)
    assert "receipts" not in result
    assert _QR not in response.text
    [block] = result["blocks"]
    assert (block["occurred_at"], block["currency"], block["needs_wallet_amount"]) == ("2026-12-07", "RUB", False)
    assert Decimal(block["receipt_total"]) == Decimal("50.00")
    [item] = block["items"]
    assert Decimal(item["amount"]) == Decimal(payment)
    [position] = item["positions"]
    assert position["quantity_hint"] is None
    assert Decimal(position["source_amount"]) == Decimal("50.00")
    assert position["amount"] == ("50" if currency == "RUB" else None)

    confirmation_headers = {"Idempotency-Key": str(uuid4())}
    confirmation = {
        "blocks": [
            {
                "id": block["id"],
                "occurred_at": block["occurred_at"],
                "wallet_amount": payment,
                "items": [
                    {
                        "category_id": item["category_id"],
                        "amount": payment,
                        "positions": [{"name": "Чай", "quantity": "0.5", "unit": "кг", "amount": payment}],
                    }
                ],
            }
        ]
    }
    saved = client.post(f"{status_url}/confirm", json=confirmation, headers=confirmation_headers)
    assert saved.status_code == 201, saved.text
    assert client.post(f"{status_url}/confirm", json=confirmation, headers=confirmation_headers).json() == saved.json()
    [expense] = client.get(path).json()["items"]
    assert expense["files"] == []
    assert Decimal(expense["legs"][0]["amount"]) == Decimal(payment)


@pytest.mark.parametrize("code", list(ExpensePreviewJobError))
def test_job_error_codes_in_list_and_status(scenario: Scenario, code: ExpensePreviewJobError) -> None:
    job_id = UUID(scenario.submit().json()["job_id"])
    url = f"{scenario.path}/ai/jobs/{job_id}"
    scenario.jobs.errors[job_id] = code
    status = scenario.client.get(url)
    assert status.status_code == 200
    assert status.json()["status"] == "failed"
    assert status.json()["error_code"] == code.value
    assert status.json()["refine_error_code"] is None
    listing = scenario.client.get(f"{scenario.path}/ai/jobs")
    assert listing.status_code == 200
    assert listing.json()["items"] == [status.json()]
    assert scenario.client.get(f"{url}/result").status_code == 409
    assert scenario.client.get(scenario.path).json()["total"] == 0


@pytest.mark.parametrize(
    "code",
    [
        ExpensePreviewJobError.NO_PRICES,
        ExpensePreviewJobError.INVALID_RESPONSE,
        ExpensePreviewJobError.PROVIDER_ERROR,
        ExpensePreviewJobError.INTERRUPTED,
        ExpensePreviewJobError.TIMEOUT,
        ExpensePreviewJobError.UNAVAILABLE,
    ],
)
def test_refinement_error_codes_leave_previous_result(scenario: Scenario, code: ExpensePreviewJobError) -> None:
    job_id = UUID(scenario.submit().json()["job_id"])
    scenario.result(job_id)
    url = f"{scenario.path}/ai/jobs/{job_id}"
    original = scenario.client.get(f"{url}/result")
    assert original.status_code == 200
    assert scenario.client.post(f"{url}/refine", json={"comment": "Уточни позиции"}).status_code == 202
    scenario.result(job_id)
    scenario.jobs.refine_errors[job_id] = code
    status = scenario.client.get(url)
    assert status.status_code == 200
    assert status.json()["status"] == "succeeded"
    assert status.json()["error_code"] is None
    assert status.json()["refine_error_code"] == code.value
    assert scenario.client.get(f"{scenario.path}/ai/jobs").json()["items"] == [status.json()]
    assert scenario.client.get(f"{url}/result").json() == original.json()
