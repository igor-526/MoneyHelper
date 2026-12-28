from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from core.entities import (
    OPERATION_TIMEZONE,
    Category,
    CategoryType,
    Currency,
    Transaction,
    TransactionLeg,
    Wallet,
    Workspace,
)
from core.exceptions import ClientError, NotFoundError
from core.schemas import TagFilter
from core.services import (
    ExpenseEquivalentService,
    ExpensePositionService,
    MoneyValidationService,
    OperationBatchService,
    OperationKindService,
    TransactionFilesService,
    TransactionService,
)
from tests.fakes import (
    InMemoryCategoryRepository,
    InMemoryCurrencyRepository,
    InMemoryExpensePositionRepository,
    InMemoryTransactionRepository,
    InMemoryWalletRepository,
    InMemoryWorkspaceRepository,
)


def make_service(
    workspaces: InMemoryWorkspaceRepository | None = None,
) -> tuple[
    TransactionService,
    InMemoryTransactionRepository,
    InMemoryWalletRepository,
    InMemoryCategoryRepository,
    InMemoryCurrencyRepository,
]:
    categories = InMemoryCategoryRepository()
    transactions = InMemoryTransactionRepository(categories)
    wallets = InMemoryWalletRepository()
    currencies = InMemoryCurrencyRepository()
    service = TransactionService(
        transactions,
        wallets,
        categories,
        currencies,
        workspaces if workspaces is not None else InMemoryWorkspaceRepository(),
        batch=OperationBatchService(
            transactions, categories, OperationKindService(transactions, categories), CategoryType.EXPENSE
        ),
        kinds=OperationKindService(transactions, categories),
        money=MoneyValidationService(currencies),
        files=TransactionFilesService(None, None, None),
        positions=ExpensePositionService(InMemoryExpensePositionRepository(transactions)),
        equivalent=ExpenseEquivalentService(transactions),
    )
    return service, transactions, wallets, categories, currencies


async def make_currency(
    currencies: InMemoryCurrencyRepository, code: str = "RUB", decimal_places: int = 2
) -> Currency:
    currency = Currency(id=uuid4(), code=code, name=code, decimal_places=decimal_places)
    await currencies.upsert_many([currency])
    return currency


async def make_wallet(wallets: InMemoryWalletRepository, workspace_id, currency_id) -> Wallet:
    wallet = Wallet(
        id=uuid4(),
        workspace_id=workspace_id,
        name="Кошелёк",
        icon="wallet",
        currency_id=currency_id,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    return await wallets.add(wallet)


async def make_category(
    categories: InMemoryCategoryRepository,
    workspace_id,
    type: CategoryType = CategoryType.EXPENSE,
    name: str | None = None,
) -> Category:
    category = Category(
        id=uuid4(),
        workspace_id=workspace_id,
        type=type,
        name=name if name is not None else f"Категория {uuid4()}",
        icon="wallet",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    return await categories.add(category)


async def test_create_transaction_with_explicit_date() -> None:
    service, _, wallets, categories, currencies = make_service()
    workspace_id = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, workspace_id, currency.id)
    category = await make_category(categories, workspace_id, CategoryType.EXPENSE)
    occurred_at = datetime(2026, 3, 1, tzinfo=UTC)

    transaction = await service.create_transaction(
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("100.50"),
        occurred_at=occurred_at,
    )

    assert transaction.wallet_id == wallet.id
    assert transaction.category_id == category.id
    assert transaction.legs == (TransactionLeg(currency_id=currency.id, amount=Decimal("100.50")),)
    assert transaction.occurred_at == occurred_at


async def test_create_transaction_without_date_uses_current_operation_time() -> None:
    service, _, wallets, categories, currencies = make_service()
    workspace_id = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, workspace_id, currency.id)
    category = await make_category(categories, workspace_id)

    before = datetime.now(OPERATION_TIMEZONE).replace(tzinfo=None)
    transaction = await service.create_transaction(
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("10"),
        occurred_at=None,
    )

    assert before <= transaction.occurred_at <= datetime.now(OPERATION_TIMEZONE).replace(tzinfo=None)


async def test_create_transaction_uses_wallet_currency() -> None:
    service, repository, wallets, categories, currencies = make_service()
    workspace_id = uuid4()
    cny = await make_currency(currencies, "CNY")
    wallet = await make_wallet(wallets, workspace_id, cny.id)
    category = await make_category(categories, workspace_id)

    transaction = await service.create_transaction(
        workspace_id, wallet_id=wallet.id, category_id=category.id, amount=Decimal("5"), occurred_at=None
    )

    assert transaction.legs == (TransactionLeg(currency_id=cny.id, amount=Decimal("5")),)
    stored = await repository.get_by_id(transaction.id, workspace_id)
    assert stored is not None
    assert stored.legs == transaction.legs


async def test_update_transaction_uses_new_wallet_currency() -> None:
    service, _, wallets, categories, currencies = make_service()
    workspace_id = uuid4()
    rub = await make_currency(currencies, "RUB")
    cny = await make_currency(currencies, "CNY")
    rub_wallet = await make_wallet(wallets, workspace_id, rub.id)
    cny_wallet = await make_wallet(wallets, workspace_id, cny.id)
    category = await make_category(categories, workspace_id)
    transaction = await service.create_transaction(
        workspace_id, wallet_id=rub_wallet.id, category_id=category.id, amount=Decimal("5"), occurred_at=None
    )

    updated = await service.update_transaction(
        transaction.id,
        workspace_id,
        wallet_id=cny_wallet.id,
        category_id=category.id,
        amount=Decimal("7"),
        occurred_at=None,
    )

    assert updated.legs == (TransactionLeg(currency_id=cny.id, amount=Decimal("7")),)


async def test_create_transaction_rejects_amount_exceeding_decimal_places() -> None:
    service, _, wallets, categories, currencies = make_service()
    workspace_id = uuid4()
    currency = await make_currency(currencies, decimal_places=2)
    wallet = await make_wallet(wallets, workspace_id, currency.id)
    category = await make_category(categories, workspace_id)

    with pytest.raises(ClientError):
        await service.create_transaction(
            workspace_id,
            wallet_id=wallet.id,
            category_id=category.id,
            amount=Decimal("1.005"),
            occurred_at=None,
        )


async def test_create_transaction_rejects_foreign_wallet() -> None:
    service, _, wallets, categories, currencies = make_service()
    owner = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, owner, currency.id)
    category = await make_category(categories, uuid4())

    with pytest.raises(NotFoundError):
        await service.create_transaction(
            uuid4(),
            wallet_id=wallet.id,
            category_id=category.id,
            amount=Decimal("1"),
            occurred_at=None,
        )


async def test_create_transaction_rejects_unknown_wallet() -> None:
    service, _, _, categories, currencies = make_service()
    workspace_id = uuid4()
    await make_currency(currencies)
    category = await make_category(categories, workspace_id)

    with pytest.raises(NotFoundError):
        await service.create_transaction(
            workspace_id,
            wallet_id=uuid4(),
            category_id=category.id,
            amount=Decimal("1"),
            occurred_at=None,
        )


async def test_create_transaction_rejects_foreign_category() -> None:
    service, _, wallets, categories, currencies = make_service()
    workspace_id = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, workspace_id, currency.id)
    category = await make_category(categories, uuid4())

    with pytest.raises(NotFoundError):
        await service.create_transaction(
            workspace_id,
            wallet_id=wallet.id,
            category_id=category.id,
            amount=Decimal("1"),
            occurred_at=None,
        )


async def test_create_transaction_rejects_unknown_category() -> None:
    service, _, wallets, _, currencies = make_service()
    workspace_id = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, workspace_id, currency.id)

    with pytest.raises(NotFoundError):
        await service.create_transaction(
            workspace_id,
            wallet_id=wallet.id,
            category_id=uuid4(),
            amount=Decimal("1"),
            occurred_at=None,
        )


async def test_get_transaction_unknown_id_raises_not_found() -> None:
    service, _, _, _, _ = make_service()

    with pytest.raises(NotFoundError):
        await service.get_transaction(uuid4(), uuid4())


async def test_get_transaction_belonging_to_another_user_raises_not_found() -> None:
    service, _, wallets, categories, currencies = make_service()
    owner = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, owner, currency.id)
    category = await make_category(categories, owner)
    transaction = await service.create_transaction(
        owner,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("1"),
        occurred_at=None,
    )

    with pytest.raises(NotFoundError):
        await service.get_transaction(transaction.id, uuid4())


async def test_update_transaction_replaces_all_fields() -> None:
    service, _, wallets, categories, currencies = make_service()
    owner = uuid4()
    rub = await make_currency(currencies, "RUB")
    wallet = await make_wallet(wallets, owner, rub.id)
    category_a = await make_category(categories, owner, CategoryType.EXPENSE)
    category_b = await make_category(categories, owner, CategoryType.EXPENSE)
    transaction = await service.create_transaction(
        owner,
        wallet_id=wallet.id,
        category_id=category_a.id,
        amount=Decimal("10"),
        occurred_at=None,
    )
    new_occurred_at = datetime(2026, 5, 1, tzinfo=UTC)

    before = datetime.now(UTC)
    updated = await service.update_transaction(
        transaction.id,
        owner,
        wallet_id=wallet.id,
        category_id=category_b.id,
        amount=Decimal("20"),
        occurred_at=new_occurred_at,
    )

    assert updated.category_id == category_b.id
    assert updated.legs == (TransactionLeg(currency_id=rub.id, amount=Decimal("20")),)
    assert updated.occurred_at == new_occurred_at
    assert updated.updated_at is not None
    assert before <= updated.updated_at <= datetime.now(UTC)


async def test_update_transaction_unknown_id_raises_not_found() -> None:
    service, _, wallets, categories, currencies = make_service()
    owner = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, owner, currency.id)
    category = await make_category(categories, owner)

    with pytest.raises(NotFoundError):
        await service.update_transaction(
            uuid4(),
            owner,
            wallet_id=wallet.id,
            category_id=category.id,
            amount=Decimal("1"),
            occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        )


async def test_update_transaction_belonging_to_another_user_raises_not_found() -> None:
    service, _, wallets, categories, currencies = make_service()
    owner = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, owner, currency.id)
    category = await make_category(categories, owner)
    transaction = await service.create_transaction(
        owner,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("1"),
        occurred_at=None,
    )

    with pytest.raises(NotFoundError):
        await service.update_transaction(
            transaction.id,
            uuid4(),
            wallet_id=wallet.id,
            category_id=category.id,
            amount=Decimal("2"),
            occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        )


async def test_delete_transaction_unknown_id_raises_not_found() -> None:
    service, _, _, _, _ = make_service()

    with pytest.raises(NotFoundError):
        await service.delete_transaction(uuid4(), uuid4())


async def test_delete_transaction_belonging_to_another_user_raises_not_found() -> None:
    service, _, wallets, categories, currencies = make_service()
    owner = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, owner, currency.id)
    category = await make_category(categories, owner)
    transaction = await service.create_transaction(
        owner,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("1"),
        occurred_at=None,
    )

    with pytest.raises(NotFoundError):
        await service.delete_transaction(transaction.id, uuid4())


async def test_delete_transaction_success() -> None:
    service, transactions, wallets, categories, currencies = make_service()
    owner = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, owner, currency.id)
    category = await make_category(categories, owner)
    transaction = await service.create_transaction(
        owner,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("1"),
        occurred_at=None,
    )

    await service.delete_transaction(transaction.id, owner)

    assert await transactions.get_by_id(transaction.id, owner) is None


async def test_list_transactions_filters_by_wallet() -> None:
    service, _, wallets, categories, currencies = make_service()
    owner = uuid4()
    currency = await make_currency(currencies)
    wallet_a = await make_wallet(wallets, owner, currency.id)
    wallet_b = await make_wallet(wallets, owner, currency.id)
    category = await make_category(categories, owner)
    await service.create_transaction(
        owner,
        wallet_id=wallet_a.id,
        category_id=category.id,
        amount=Decimal("1"),
        occurred_at=None,
    )
    await service.create_transaction(
        owner,
        wallet_id=wallet_b.id,
        category_id=category.id,
        amount=Decimal("1"),
        occurred_at=None,
    )

    items, total = await service.list_transactions(
        owner, wallet_id=wallet_a.id, category_id=None, date_from=None, date_to=None, limit=20, offset=0
    )

    assert total == 1
    assert items[0].wallet_id == wallet_a.id


async def test_list_transactions_filters_by_category() -> None:
    service, _, wallets, categories, currencies = make_service()
    owner = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, owner, currency.id)
    category_a = await make_category(categories, owner)
    category_b = await make_category(categories, owner)
    await service.create_transaction(
        owner,
        wallet_id=wallet.id,
        category_id=category_a.id,
        amount=Decimal("1"),
        occurred_at=None,
    )
    await service.create_transaction(
        owner,
        wallet_id=wallet.id,
        category_id=category_b.id,
        amount=Decimal("1"),
        occurred_at=None,
    )

    items, total = await service.list_transactions(
        owner, wallet_id=None, category_id=category_a.id, date_from=None, date_to=None, limit=20, offset=0
    )

    assert total == 1
    assert items[0].category_id == category_a.id


async def test_list_transactions_returns_only_expenses() -> None:
    service, transactions, wallets, categories, currencies = make_service()
    owner = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, owner, currency.id)
    income_category = await make_category(categories, owner, CategoryType.INCOME)
    expense_category = await make_category(categories, owner, CategoryType.EXPENSE)
    await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=owner,
            wallet_id=wallet.id,
            category_id=income_category.id,
            legs=(TransactionLeg(currency_id=currency.id, amount=Decimal("1")),),
            occurred_at=datetime(2026, 1, 1),
        )
    )
    expense = await service.create_transaction(
        owner,
        wallet_id=wallet.id,
        category_id=expense_category.id,
        amount=Decimal("1"),
        occurred_at=None,
    )

    items, total = await service.list_transactions(
        owner, wallet_id=None, category_id=None, date_from=None, date_to=None, limit=20, offset=0
    )

    assert total == 1
    assert [item.id for item in items] == [expense.id]


async def test_create_transaction_rejects_income_category() -> None:
    service, _, wallets, categories, currencies = make_service()
    owner = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, owner, currency.id)
    category = await make_category(categories, owner, CategoryType.INCOME)

    with pytest.raises(ClientError):
        await service.create_transaction(
            owner,
            wallet_id=wallet.id,
            category_id=category.id,
            amount=Decimal("1"),
            occurred_at=None,
        )


async def test_update_transaction_rejects_income_category() -> None:
    service, _, wallets, categories, currencies = make_service()
    owner = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, owner, currency.id)
    expense_category = await make_category(categories, owner, CategoryType.EXPENSE)
    income_category = await make_category(categories, owner, CategoryType.INCOME)
    transaction = await service.create_transaction(
        owner,
        wallet_id=wallet.id,
        category_id=expense_category.id,
        amount=Decimal("1"),
        occurred_at=None,
    )

    with pytest.raises(ClientError):
        await service.update_transaction(
            transaction.id,
            owner,
            wallet_id=wallet.id,
            category_id=income_category.id,
            amount=Decimal("1"),
            occurred_at=None,
        )


async def test_topup_is_not_accessible_as_transaction() -> None:
    service, transactions, wallets, categories, currencies = make_service()
    owner = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, owner, currency.id)
    income_category = await make_category(categories, owner, CategoryType.INCOME)
    topup = await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=owner,
            wallet_id=wallet.id,
            category_id=income_category.id,
            legs=(TransactionLeg(currency_id=currency.id, amount=Decimal("1")),),
            occurred_at=datetime(2026, 1, 1),
        )
    )

    with pytest.raises(NotFoundError):
        await service.get_transaction(topup.id, owner)
    with pytest.raises(NotFoundError):
        await service.update_transaction(
            topup.id,
            owner,
            wallet_id=wallet.id,
            category_id=income_category.id,
            amount=Decimal("1"),
            occurred_at=None,
        )
    with pytest.raises(NotFoundError):
        await service.delete_transaction(topup.id, owner)
    assert await transactions.get_by_id(topup.id, owner) is not None


async def test_list_transactions_filters_by_date_range() -> None:
    service, _, wallets, categories, currencies = make_service()
    owner = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, owner, currency.id)
    category = await make_category(categories, owner)
    early = await service.create_transaction(
        owner,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("1"),
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    await service.create_transaction(
        owner,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("1"),
        occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
    )

    items, total = await service.list_transactions(
        owner,
        wallet_id=None,
        category_id=None,
        date_from=datetime(2025, 12, 1, tzinfo=UTC),
        date_to=datetime(2026, 2, 1, tzinfo=UTC),
        limit=20,
        offset=0,
    )

    assert total == 1
    assert items[0].id == early.id


async def test_list_transactions_rejects_date_from_after_date_to() -> None:
    service, _, _, _, _ = make_service()

    with pytest.raises(ClientError):
        await service.list_transactions(
            uuid4(),
            wallet_id=None,
            category_id=None,
            date_from=datetime(2026, 2, 1, tzinfo=UTC),
            date_to=datetime(2026, 1, 1, tzinfo=UTC),
            limit=20,
            offset=0,
        )


async def test_create_transaction_with_comment() -> None:
    service, _, wallets, categories, currencies = make_service()
    workspace_id = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, workspace_id, currency.id)
    category = await make_category(categories, workspace_id, CategoryType.EXPENSE)

    transaction = await service.create_transaction(
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("10"),
        occurred_at=None,
        comment="Серый рюкзак",
    )

    assert transaction.comment == "Серый рюкзак"


async def test_create_transaction_without_comment_defaults_to_none() -> None:
    service, _, wallets, categories, currencies = make_service()
    workspace_id = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, workspace_id, currency.id)
    category = await make_category(categories, workspace_id, CategoryType.EXPENSE)

    transaction = await service.create_transaction(
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("10"),
        occurred_at=None,
    )

    assert transaction.comment is None


async def test_update_transaction_sets_and_clears_comment() -> None:
    service, _, wallets, categories, currencies = make_service()
    workspace_id = uuid4()
    currency = await make_currency(currencies)
    wallet = await make_wallet(wallets, workspace_id, currency.id)
    category = await make_category(categories, workspace_id, CategoryType.EXPENSE)
    transaction = await service.create_transaction(
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("10"),
        occurred_at=None,
        comment="Исходный комментарий",
    )

    with_new_comment = await service.update_transaction(
        transaction.id,
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("10"),
        occurred_at=None,
        comment="Новый комментарий",
    )
    assert with_new_comment.comment == "Новый комментарий"

    cleared = await service.update_transaction(
        transaction.id,
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        amount=Decimal("10"),
        occurred_at=None,
    )
    assert cleared.comment is None


async def test_expense_equivalent_supports_full_amount_precision() -> None:
    workspaces = InMemoryWorkspaceRepository()
    service, transactions, wallets, categories, currencies = make_service(workspaces)
    workspace_id = uuid4()
    base = await make_currency(currencies, code="USD", decimal_places=8)
    quote = await make_currency(currencies, code="RUB")
    await workspaces.add(Workspace(id=workspace_id, user_id=uuid4(), name="Тестовый", currency_id=quote.id))
    wallet = await make_wallet(wallets, workspace_id, base.id)
    expense_category = await make_category(categories, workspace_id)
    income_category = await make_category(categories, workspace_id, CategoryType.INCOME)
    occurred_at = datetime(2026, 1, 1, 12)
    await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=workspace_id,
            wallet_id=wallet.id,
            category_id=income_category.id,
            legs=(
                TransactionLeg(currency_id=base.id, amount=Decimal("0.00000001")),
                TransactionLeg(currency_id=quote.id, amount=Decimal("1000000000000000")),
            ),
            occurred_at=occurred_at,
            exclude_from_analytics=True,
        )
    )
    expense = await service.create_transaction(
        workspace_id,
        wallet_id=wallet.id,
        category_id=expense_category.id,
        amount=Decimal("9999999999999999"),
        occurred_at=occurred_at,
    )

    resolved = await service.get_transaction(expense.id, workspace_id)

    assert resolved.workspace_amount == Decimal("999999999999999900000000000000000000000.00")


async def test_transaction_tags_lifecycle_and_auto_topup_sync() -> None:
    workspaces = InMemoryWorkspaceRepository()
    service, transactions, wallets, categories, currencies = make_service(workspaces)
    workspace_id = uuid4()
    rub = await make_currency(currencies, code="RUB")
    cny = await make_currency(currencies, code="CNY")
    await workspaces.add(Workspace(id=workspace_id, user_id=uuid4(), name="Т", currency_id=rub.id))
    income_category = await make_category(categories, workspace_id, CategoryType.INCOME)
    expense_category = await make_category(categories, workspace_id, CategoryType.EXPENSE)
    cny_wallet = await wallets.add(
        Wallet(
            id=uuid4(),
            workspace_id=workspace_id,
            name="CNY",
            icon="wallet",
            currency_id=cny.id,
            auto_topup_category_id=income_category.id,
        )
    )

    created = await service.create_transaction(
        workspace_id,
        wallet_id=cny_wallet.id,
        category_id=expense_category.id,
        amount=Decimal("10"),
        auto_topup_amount=Decimal("120"),
        occurred_at=datetime(2026, 1, 10, 12),
        tags=["  Пекин ", "такси", "ПЕКИН"],
    )
    assert created.tags == ("пекин", "такси")
    linked = (await transactions.list_linked_topups(workspace_id, [created.id]))[created.id]
    assert linked.tags == ("пекин", "такси")

    updated = await service.update_transaction(
        created.id,
        workspace_id,
        wallet_id=cny_wallet.id,
        category_id=expense_category.id,
        amount=Decimal("10"),
        auto_topup_amount=Decimal("120"),
        occurred_at=datetime(2026, 1, 10, 12),
        tags=["обед"],
    )
    assert updated.tags == ("обед",)
    linked = (await transactions.list_linked_topups(workspace_id, [created.id]))[created.id]
    assert linked.tags == ("обед",)

    # PUT без tags очищает теги и у расхода, и у связанного автопополнения
    cleared = await service.update_transaction(
        created.id,
        workspace_id,
        wallet_id=cny_wallet.id,
        category_id=expense_category.id,
        amount=Decimal("10"),
        auto_topup_amount=Decimal("120"),
        occurred_at=datetime(2026, 1, 10, 12),
    )
    assert cleared.tags == ()
    linked = (await transactions.list_linked_topups(workspace_id, [created.id]))[created.id]
    assert linked.tags == ()

    with pytest.raises(ClientError):
        await service.create_transaction(
            workspace_id,
            wallet_id=cny_wallet.id,
            category_id=expense_category.id,
            amount=Decimal("5"),
            occurred_at=None,
            tags=["#такси"],
        )


async def test_list_transactions_supports_all_tag_filter_states_with_other_filters() -> None:
    service, _, wallets, categories, currencies = make_service()
    workspace_id = uuid4()
    rub = await make_currency(currencies, code="RUB")
    w1 = await make_wallet(wallets, workspace_id, rub.id)
    w2 = await make_wallet(wallets, workspace_id, rub.id)
    cat = await make_category(categories, workspace_id)

    t_cafe = await service.create_transaction(
        workspace_id, wallet_id=w1.id, category_id=cat.id, amount=Decimal("10"), occurred_at=None, tags=["кафе"]
    )
    t_taxi = await service.create_transaction(
        workspace_id, wallet_id=w1.id, category_id=cat.id, amount=Decimal("20"), occurred_at=None, tags=["такси"]
    )
    t_empty = await service.create_transaction(
        workspace_id, wallet_id=w1.id, category_id=cat.id, amount=Decimal("30"), occurred_at=None
    )
    await service.create_transaction(
        workspace_id, wallet_id=w2.id, category_id=cat.id, amount=Decimal("40"), occurred_at=None, tags=["кафе"]
    )

    base_kwargs = {"wallet_id": None, "category_id": None, "date_from": None, "date_to": None}
    items, total = await service.list_transactions(workspace_id, **base_kwargs, limit=20, offset=0)
    assert total == 4 and len(items) == 4

    items, total = await service.list_transactions(
        workspace_id,
        **base_kwargs,
        wallet_ids=[w1.id],
        tag_filter=TagFilter(tags=("кафе", "такси")),
        limit=1,
        offset=0,
    )
    assert total == 2
    assert len(items) == 1
    assert items[0].id in {t_cafe.id, t_taxi.id}

    items, total = await service.list_transactions(
        workspace_id, **base_kwargs, tag_filter=TagFilter(untagged=True), limit=20, offset=0
    )
    assert total == 1
    assert [t.id for t in items] == [t_empty.id]

    items, total = await service.list_transactions(
        workspace_id,
        **base_kwargs,
        wallet_ids=[w1.id],
        tag_filter=TagFilter(tags=("кафе",), untagged=True),
        limit=20,
        offset=0,
    )
    assert total == 2
    assert {t.id for t in items} == {t_cafe.id, t_empty.id}

    items, total = await service.list_transactions(
        workspace_id, **base_kwargs, tag_filter=TagFilter(tags=(), untagged=False), limit=20, offset=0
    )
    assert total == 0 and items == []
