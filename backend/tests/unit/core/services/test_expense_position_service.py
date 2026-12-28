import asyncio
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from core.entities import ExpensePosition, Transaction, TransactionLeg
from core.schemas import ExpensePreviewJobResult, LockedWalletSettings
from core.schemas.api import (
    ExpensePositionCompatibleInput,
    ExpensePositionInput,
    ExpensePositionUpdate,
    ExpensePreviewBlock,
    ExpensePreviewConfirm,
    ExpensePreviewConfirmBlock,
    ExpensePreviewConfirmItem,
    ExpensePreviewItem,
)
from core.services import ExpensePositionService, ExpensePreviewConfirmationService
from tests.fakes import InMemoryExpensePositionRepository
from tests.unit.core.services.test_transaction_service import make_category, make_currency, make_service, make_wallet


def _position(name: str, amount: str = "10") -> ExpensePositionInput:
    return ExpensePositionInput(name=name, quantity=Decimal("1"), amount=Decimal(amount))


async def _environment() -> tuple:
    service, transactions, wallets, categories, currencies = make_service()
    workspace_id = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, workspace_id, currency.id)
    category = await make_category(categories, workspace_id)
    return service, workspace_id, wallet, category, currency, service._positions._repository


async def test_create_binds_existing_and_new_products() -> None:
    service, workspace_id, wallet, category, _, repo = await _environment()
    milk_id = uuid4()
    repo.products[(workspace_id, "Молоко")] = milk_id

    await service.create_transaction(
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("30"),
        occurred_at=datetime(2026, 3, 1),
        positions=[_position("Молоко"), _position("Сыр", "20")],
    )

    assert repo.products[(workspace_id, "Молоко")] == milk_id
    assert (workspace_id, "Сыр") in repo.products
    assert (workspace_id, "молоко") not in repo.products


async def test_update_moves_position_to_another_product_and_keeps_previous() -> None:
    service, workspace_id, wallet, category, _, repo = await _environment()
    created = await service.create_transaction(
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("10"),
        occurred_at=datetime(2026, 3, 1),
        positions=[_position("Молоко")],
    )
    milk_id = repo.products[(workspace_id, "Молоко")]

    updated = await service.update_transaction(
        created.id,
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("10"),
        occurred_at=datetime(2026, 3, 1),
        positions=[
            ExpensePositionUpdate(id=created.positions[0].id, name="Сыр", quantity=Decimal("1"), amount=Decimal("10"))
        ],
    )

    assert updated.positions[0].name == "Сыр"
    assert repo.products[(workspace_id, "Молоко")] == milk_id
    assert (workspace_id, "Сыр") in repo.products


async def test_ai_confirmation_and_repeat_bind_products_once() -> None:
    service, workspace_id, wallet, category, _, repo = await _environment()
    job_id = uuid4()
    preview = ExpensePreviewJobResult(
        wallet_id=wallet.id,
        wallet_amount=Decimal("10"),
        currency="RUB",
        blocks=[
            ExpensePreviewBlock(
                id="b1",
                occurred_at=date(2026, 12, 10),
                currency="RUB",
                receipt_total=Decimal("10"),
                items=[ExpensePreviewItem(category_id=category.id, amount=Decimal("10"))],
                needs_wallet_amount=False,
            )
        ],
        warnings=[],
    )

    class Jobs:
        def __init__(self) -> None:
            self.ids: list[UUID] | None = None
            self.key: UUID | None = None
            self.digest: str | None = None

        async def lock_confirmation(
            self, workspace_id: UUID, user_id: UUID, job_id: UUID
        ) -> tuple[ExpensePreviewJobResult | None, UUID | None, str | None, list[UUID] | None]:
            return preview, self.key, self.digest, self.ids

        async def lock_wallet_settings(
            self, workspace_id: UUID, wallet_id: UUID, *, lock_workspace: bool
        ) -> LockedWalletSettings:
            return LockedWalletSettings(currency="RUB", workspace_currency="RUB", auto_topup_category_id=None)

        async def list_file_ids(self, job_id: UUID) -> list[UUID]:
            return []

        async def mark_confirmed(
            self, job_id: UUID, key: UUID, fingerprint: str, expense_ids: list[UUID], confirmed_at: datetime
        ) -> None:
            self.ids = expense_ids
            self.key = key
            self.digest = fingerprint

    jobs = Jobs()
    confirmation = ExpensePreviewConfirmationService(jobs, service)
    body = ExpensePreviewConfirm(
        blocks=[
            ExpensePreviewConfirmBlock(
                id="b1",
                occurred_at=date(2026, 12, 10),
                wallet_amount=Decimal("10"),
                items=[
                    ExpensePreviewConfirmItem(
                        category_id=category.id,
                        amount=Decimal("10"),
                        positions=[
                            ExpensePositionCompatibleInput(name="Молоко", quantity=Decimal("1"), amount=Decimal("10"))
                        ],
                    )
                ],
            )
        ]
    )
    key = uuid4()
    first = await confirmation.confirm(workspace_id, uuid4(), job_id, key, body)
    second = await confirmation.confirm(workspace_id, uuid4(), job_id, key, body)

    assert first == second
    assert list(repo.products) == [(workspace_id, "Молоко")]


async def test_parallel_resolve_keeps_one_product() -> None:
    transactions = make_service()[1]
    repo = InMemoryExpensePositionRepository(transactions)
    workspace_id = uuid4()
    first, second = await asyncio.gather(
        repo.resolve_product_ids(workspace_id, ["Молоко"]),
        repo.resolve_product_ids(workspace_id, ["Молоко"]),
    )
    assert first["Молоко"] == second["Молоко"]
    assert list(repo.products) == [(workspace_id, "Молоко")]


async def test_replace_error_propagates_after_product_bind() -> None:
    transactions = make_service()[1]
    repo = InMemoryExpensePositionRepository(transactions)
    service = ExpensePositionService(repo)
    workspace_id = uuid4()
    currency_id = uuid4()
    transaction = Transaction(
        workspace_id=workspace_id,
        wallet_id=uuid4(),
        category_id=uuid4(),
        legs=(TransactionLeg(currency_id=currency_id, amount=Decimal("10")),),
        occurred_at=datetime(2026, 3, 1),
        created_at=datetime(2026, 3, 1),
    )
    positions = (ExpensePosition(name="Молоко", quantity=Decimal("1"), unit=None, amount=Decimal("10")),)

    async def fail_replace(*args: object, **kwargs: object) -> None:
        raise RuntimeError("сбой сохранения")

    repo.replace = fail_replace  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="сбой сохранения"):
        await service.replace(transaction, (), positions)
    assert (workspace_id, "Молоко") in repo.products


async def test_prepare_update_without_rows_keeps_positions() -> None:
    service, workspace_id, wallet, category, currency, repo = await _environment()
    created = await service.create_transaction(
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("10"),
        occurred_at=datetime(2026, 3, 1),
        positions=[_position("Молоко")],
    )
    prepared = await service._positions.prepare_update(created, None, currency)
    assert prepared == created.positions
    assert (workspace_id, "Молоко") in repo.products
