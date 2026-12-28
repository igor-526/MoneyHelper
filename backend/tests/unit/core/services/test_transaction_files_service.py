from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from core.entities import Category, CategoryType, Currency, StoredFile, TransactionLeg, Wallet, Workspace
from core.exceptions import NotFoundError
from core.services import (
    ExpenseEquivalentService,
    ExpensePositionService,
    MoneyValidationService,
    OperationBatchService,
    OperationKindService,
    TopupService,
    TransactionFilesService,
    TransactionService,
)
from core.strategies import CrossCurrencyTopupLegs, SameCurrencyTopupLegs
from tests.fakes import (
    FakeS3UrlBuilder,
    InMemoryCategoryRepository,
    InMemoryCurrencyRepository,
    InMemoryExpensePositionRepository,
    InMemoryFileRepository,
    InMemoryTransactionFileRepository,
    InMemoryTransactionRepository,
    InMemoryWalletRepository,
    InMemoryWorkspaceRepository,
)


def _stored_file(workspace_id: UUID, name: str, content_type: str = "image/jpeg") -> StoredFile:
    fid = uuid4()
    return StoredFile(
        id=fid,
        workspace_id=workspace_id,
        original_filename=name,
        stored_filename=name,
        storage_key=f"{workspace_id}/{name}",
        content_type=content_type,
        size_bytes=512,
        image_width=100 if content_type.startswith("image/") else None,
        image_height=100 if content_type.startswith("image/") else None,
        is_animated=False if content_type.startswith("image/") else None,
        created_at=datetime.now(UTC),
    )


async def _setup():
    currencies = InMemoryCurrencyRepository()
    rub = Currency(id=uuid4(), code="RUB", name="Рубль", decimal_places=2)
    await currencies.upsert_many([rub])

    workspaces = InMemoryWorkspaceRepository()
    ws_id = uuid4()
    workspaces.seed(Workspace(id=ws_id, user_id=uuid4(), name="WS", currency_id=rub.id))

    wallets = InMemoryWalletRepository()
    wallet = await wallets.add(Wallet(id=uuid4(), workspace_id=ws_id, name="Карта", icon="wallet", currency_id=rub.id))
    categories = InMemoryCategoryRepository()
    expense_cat = await categories.add(
        Category(
            id=uuid4(),
            workspace_id=ws_id,
            type=CategoryType.EXPENSE,
            name="Еда",
            icon="wallet",
        )
    )
    income_cat = await categories.add(
        Category(
            id=uuid4(),
            workspace_id=ws_id,
            type=CategoryType.INCOME,
            name="Доход",
            icon="wallet",
        )
    )
    transactions = InMemoryTransactionRepository(categories)
    files = InMemoryFileRepository()
    tx_files = InMemoryTransactionFileRepository(files)
    url_builder = FakeS3UrlBuilder("http://localhost:9000/moneyhelper")

    kinds = OperationKindService(transactions, categories)
    money = MoneyValidationService(currencies)
    attachments = TransactionFilesService(files, tx_files, url_builder)
    tx_service = TransactionService(
        transactions,
        wallets,
        categories,
        currencies,
        workspaces,
        batch=OperationBatchService(transactions, categories, kinds, CategoryType.EXPENSE),
        kinds=kinds,
        money=money,
        files=attachments,
        positions=ExpensePositionService(InMemoryExpensePositionRepository(transactions)),
        equivalent=ExpenseEquivalentService(transactions),
    )
    topup_service = TopupService(
        transactions,
        wallets,
        categories,
        currencies,
        workspaces,
        (SameCurrencyTopupLegs(), CrossCurrencyTopupLegs()),
        batch=OperationBatchService(transactions, categories, kinds, CategoryType.INCOME),
        kinds=kinds,
        money=money,
        files=attachments,
    )
    return ws_id, rub, wallet, expense_cat, income_cat, files, tx_files, tx_service, topup_service


async def test_transaction_attachments_create_list_update_and_isolation() -> None:
    ws_id, _, wallet, expense_cat, _, files, tx_files, tx_service, _ = await _setup()
    f1 = files.seed(_stored_file(ws_id, "receipt.jpg", "image/jpeg"))
    f2 = files.seed(_stored_file(ws_id, "invoice.pdf", "application/pdf"))
    foreign = files.seed(_stored_file(uuid4(), "other.jpg", "image/jpeg"))

    with pytest.raises(NotFoundError, match="Файл не найден"):
        await tx_service.create_transaction(
            ws_id,
            wallet_id=wallet.id,
            category_id=expense_cat.id,
            amount=Decimal("100"),
            occurred_at=datetime(2026, 12, 10, 12, 0),
            file_ids=[foreign.id],
        )

    created = await tx_service.create_transaction(
        ws_id,
        wallet_id=wallet.id,
        category_id=expense_cat.id,
        amount=Decimal("100"),
        occurred_at=datetime(2026, 12, 10, 12, 0),
        file_ids=[f1.id, f2.id, f1.id],
    )
    assert [(a.id, a.is_image) for a in created.files] == [(f1.id, True), (f2.id, False)]

    loaded = await tx_service.get_transaction(created.id, ws_id)
    assert [a.id for a in loaded.files] == [f1.id, f2.id]

    listed, total = await tx_service.list_transactions(
        ws_id, wallet_id=None, category_id=None, date_from=None, date_to=None, limit=20, offset=0
    )
    assert total == 1
    assert [a.id for a in listed[0].files] == [f1.id, f2.id]

    updated = await tx_service.update_transaction(
        created.id,
        ws_id,
        wallet_id=wallet.id,
        category_id=expense_cat.id,
        amount=Decimal("150"),
        occurred_at=datetime(2026, 12, 10, 12, 0),
        file_ids=[f2.id],
    )
    assert [a.id for a in updated.files] == [f2.id]

    detached = await tx_service.update_transaction(
        created.id,
        ws_id,
        wallet_id=wallet.id,
        category_id=expense_cat.id,
        amount=Decimal("150"),
        occurred_at=datetime(2026, 12, 10, 12, 0),
        file_ids=[],
    )
    assert detached.files == ()
    assert created.id not in tx_files.links
    assert f1.id in files.items and f2.id in files.items


async def test_topup_attachments_create_list_update_and_isolation() -> None:
    ws_id, rub, wallet, _, income_cat, files, tx_files, _, topup_service = await _setup()
    f1 = files.seed(_stored_file(ws_id, "salary.pdf", "application/pdf"))
    foreign = files.seed(_stored_file(uuid4(), "foreign.pdf", "application/pdf"))
    leg = TransactionLeg(currency_id=rub.id, amount=Decimal("500"))

    with pytest.raises(NotFoundError, match="Файл не найден"):
        await topup_service.create_topup(
            ws_id,
            wallet_id=wallet.id,
            category_id=income_cat.id,
            legs=[leg],
            occurred_at=datetime(2026, 12, 10, 12, 0),
            file_ids=[foreign.id],
        )

    created = await topup_service.create_topup(
        ws_id,
        wallet_id=wallet.id,
        category_id=income_cat.id,
        legs=[leg],
        occurred_at=datetime(2026, 12, 10, 12, 0),
        file_ids=[f1.id],
    )
    assert [a.id for a in created.files] == [f1.id]

    loaded = await topup_service.get_topup(created.id, ws_id)
    assert [a.id for a in loaded.files] == [f1.id]

    listed, total = await topup_service.list_topups(
        ws_id, wallet_id=None, category_id=None, date_from=None, date_to=None, limit=20, offset=0
    )
    assert total == 1
    assert [a.id for a in listed[0].files] == [f1.id]

    detached = await topup_service.update_topup(
        created.id,
        ws_id,
        wallet_id=wallet.id,
        category_id=income_cat.id,
        legs=[leg],
        occurred_at=datetime(2026, 12, 10, 12, 0),
        file_ids=[],
    )
    assert detached.files == ()
    assert created.id not in tx_files.links
    assert f1.id in files.items
