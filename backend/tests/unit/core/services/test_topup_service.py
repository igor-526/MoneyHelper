from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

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
from core.exceptions import ClientError, ConflictError, NotFoundError
from core.schemas import TagFilter
from core.services import (
    MoneyValidationService,
    OperationBatchService,
    OperationKindService,
    TopupService,
    TransactionFilesService,
)
from core.strategies import CrossCurrencyTopupLegs, SameCurrencyTopupLegs
from tests.fakes import (
    InMemoryCategoryRepository,
    InMemoryCurrencyRepository,
    InMemoryTransactionRepository,
    InMemoryWalletRepository,
    InMemoryWorkspaceRepository,
)


class Environment:
    def __init__(self) -> None:
        self.categories = InMemoryCategoryRepository()
        self.transactions = InMemoryTransactionRepository(self.categories)
        self.wallets = InMemoryWalletRepository()
        self.currencies = InMemoryCurrencyRepository()
        self.workspaces = InMemoryWorkspaceRepository()
        self.service = TopupService(
            self.transactions,
            self.wallets,
            self.categories,
            self.currencies,
            self.workspaces,
            (SameCurrencyTopupLegs(), CrossCurrencyTopupLegs()),
            batch=OperationBatchService(
                self.transactions,
                self.categories,
                OperationKindService(self.transactions, self.categories),
                CategoryType.INCOME,
            ),
            kinds=OperationKindService(self.transactions, self.categories),
            money=MoneyValidationService(self.currencies),
            files=TransactionFilesService(None, None, None),
        )

    async def currency(self, code: str, decimal_places: int = 2) -> Currency:
        currency = Currency(id=uuid4(), code=code, name=code, decimal_places=decimal_places)
        await self.currencies.upsert_many([currency])
        return currency

    async def workspace(self, currency: Currency) -> UUID:
        workspace = Workspace(
            id=uuid4(),
            user_id=uuid4(),
            name="Воркспейс",
            currency_id=currency.id,
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
        await self.workspaces.add(workspace)
        return workspace.id

    async def wallet(self, workspace_id: UUID, currency: Currency) -> Wallet:
        return await self.wallets.add(
            Wallet(
                id=uuid4(),
                workspace_id=workspace_id,
                name="Кошелёк",
                icon="wallet",
                currency_id=currency.id,
                created_at=datetime(2026, 1, 1, tzinfo=UTC),
            )
        )

    async def category(self, workspace_id: UUID, type: CategoryType = CategoryType.INCOME) -> Category:
        return await self.categories.add(
            Category(
                id=uuid4(),
                workspace_id=workspace_id,
                type=type,
                name=f"Категория {uuid4()}",
                icon="wallet",
                created_at=datetime(2026, 1, 1, tzinfo=UTC),
            )
        )


def leg(currency: Currency, amount: str) -> TransactionLeg:
    return TransactionLeg(currency_id=currency.id, amount=Decimal(amount))


async def test_create_topup_with_single_leg_when_currencies_match() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    workspace_id = await env.workspace(cny)
    wallet = await env.wallet(workspace_id, cny)
    category = await env.category(workspace_id)

    before = datetime.now(OPERATION_TIMEZONE).replace(tzinfo=None)
    topup = await env.service.create_topup(
        workspace_id, wallet_id=wallet.id, category_id=category.id, legs=[leg(cny, "100")], occurred_at=None
    )

    assert topup.legs == (leg(cny, "100"),)
    assert before <= topup.occurred_at <= datetime.now(OPERATION_TIMEZONE).replace(tzinfo=None)


async def test_create_topup_with_two_legs_when_currencies_differ() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    rub = await env.currency("RUB")
    workspace_id = await env.workspace(cny)
    wallet = await env.wallet(workspace_id, rub)
    category = await env.category(workspace_id)

    topup = await env.service.create_topup(
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        legs=[leg(cny, "780"), leg(rub, "10000")],
        occurred_at=datetime(2026, 3, 1, tzinfo=UTC),
        comment="Обмен",
    )

    assert {item.currency_id for item in topup.legs} == {cny.id, rub.id}
    assert topup.occurred_at == datetime(2026, 3, 1, tzinfo=UTC)
    assert topup.comment == "Обмен"


@pytest.mark.parametrize(
    ("workspace_code", "wallet_code", "leg_codes"),
    [
        ("CNY", "RUB", ["RUB"]),
        ("CNY", "RUB", ["CNY"]),
        ("CNY", "CNY", ["CNY", "RUB"]),
        ("CNY", "RUB", ["CNY", "USDT"]),
        ("CNY", "RUB", ["CNY", "RUB", "USDT"]),
        ("CNY", "RUB", []),
    ],
)
async def test_create_topup_rejects_wrong_currency_set(
    workspace_code: str, wallet_code: str, leg_codes: list[str]
) -> None:
    env = Environment()
    currencies = {code: await env.currency(code) for code in {"CNY", "RUB", "USDT"}}
    workspace_id = await env.workspace(currencies[workspace_code])
    wallet = await env.wallet(workspace_id, currencies[wallet_code])
    category = await env.category(workspace_id)

    with pytest.raises(ClientError):
        await env.service.create_topup(
            workspace_id,
            wallet_id=wallet.id,
            category_id=category.id,
            legs=[leg(currencies[code], "1") for code in leg_codes],
            occurred_at=None,
        )


async def test_create_topup_error_lists_missing_and_extra_currency_codes() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    rub = await env.currency("RUB")
    usdt = await env.currency("USDT")
    workspace_id = await env.workspace(cny)
    wallet = await env.wallet(workspace_id, rub)
    category = await env.category(workspace_id)

    with pytest.raises(ClientError) as error:
        await env.service.create_topup(
            workspace_id,
            wallet_id=wallet.id,
            category_id=category.id,
            legs=[leg(cny, "1"), leg(usdt, "1")],
            occurred_at=None,
        )

    assert "RUB" in str(error.value)
    assert "USDT" in str(error.value)


async def test_create_topup_rejects_duplicate_currency() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    workspace_id = await env.workspace(cny)
    wallet = await env.wallet(workspace_id, cny)
    category = await env.category(workspace_id)

    with pytest.raises(ClientError):
        await env.service.create_topup(
            workspace_id,
            wallet_id=wallet.id,
            category_id=category.id,
            legs=[leg(cny, "1"), leg(cny, "2")],
            occurred_at=None,
        )


async def test_create_topup_rejects_expense_category() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    workspace_id = await env.workspace(cny)
    wallet = await env.wallet(workspace_id, cny)
    category = await env.category(workspace_id, CategoryType.EXPENSE)

    with pytest.raises(ClientError):
        await env.service.create_topup(
            workspace_id, wallet_id=wallet.id, category_id=category.id, legs=[leg(cny, "1")], occurred_at=None
        )


@pytest.mark.parametrize("amount", ["0", "-1", "1.001"])
async def test_create_topup_rejects_invalid_amount(amount: str) -> None:
    env = Environment()
    cny = await env.currency("CNY")
    workspace_id = await env.workspace(cny)
    wallet = await env.wallet(workspace_id, cny)
    category = await env.category(workspace_id)

    with pytest.raises(ClientError):
        await env.service.create_topup(
            workspace_id, wallet_id=wallet.id, category_id=category.id, legs=[leg(cny, amount)], occurred_at=None
        )


async def test_create_topup_checks_precision_per_leg_currency() -> None:
    env = Environment()
    cny = await env.currency("CNY", decimal_places=2)
    usdt = await env.currency("USDT", decimal_places=6)
    workspace_id = await env.workspace(cny)
    wallet = await env.wallet(workspace_id, usdt)
    category = await env.category(workspace_id)

    topup = await env.service.create_topup(
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        legs=[leg(cny, "100.50"), leg(usdt, "13.123456")],
        occurred_at=None,
    )
    assert len(topup.legs) == 2

    with pytest.raises(ClientError):
        await env.service.create_topup(
            workspace_id,
            wallet_id=wallet.id,
            category_id=category.id,
            legs=[leg(cny, "100.505"), leg(usdt, "13")],
            occurred_at=None,
        )


async def test_create_topup_rejects_foreign_wallet_and_category() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    workspace_id = await env.workspace(cny)
    other_workspace_id = await env.workspace(cny)
    wallet = await env.wallet(workspace_id, cny)
    category = await env.category(workspace_id)
    foreign_wallet = await env.wallet(other_workspace_id, cny)
    foreign_category = await env.category(other_workspace_id)

    with pytest.raises(NotFoundError):
        await env.service.create_topup(
            workspace_id, wallet_id=foreign_wallet.id, category_id=category.id, legs=[leg(cny, "1")], occurred_at=None
        )
    with pytest.raises(NotFoundError):
        await env.service.create_topup(
            workspace_id, wallet_id=wallet.id, category_id=foreign_category.id, legs=[leg(cny, "1")], occurred_at=None
        )


async def test_create_topup_rejects_unknown_workspace() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    workspace_id = uuid4()
    wallet = await env.wallet(workspace_id, cny)
    category = await env.category(workspace_id)

    with pytest.raises(NotFoundError):
        await env.service.create_topup(
            workspace_id, wallet_id=wallet.id, category_id=category.id, legs=[leg(cny, "1")], occurred_at=None
        )


async def test_get_topup_returns_topup_and_hides_expense_and_foreign() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    workspace_id = await env.workspace(cny)
    wallet = await env.wallet(workspace_id, cny)
    income = await env.category(workspace_id)
    expense_category = await env.category(workspace_id, CategoryType.EXPENSE)
    topup = await env.service.create_topup(
        workspace_id, wallet_id=wallet.id, category_id=income.id, legs=[leg(cny, "1")], occurred_at=None
    )
    expense = await env.transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=workspace_id,
            wallet_id=wallet.id,
            category_id=expense_category.id,
            legs=(leg(cny, "1"),),
            occurred_at=datetime(2026, 1, 1),
        )
    )

    assert (await env.service.get_topup(topup.id, workspace_id)).id == topup.id
    with pytest.raises(NotFoundError):
        await env.service.get_topup(expense.id, workspace_id)
    with pytest.raises(NotFoundError):
        await env.service.get_topup(topup.id, uuid4())


async def test_list_topups_returns_only_topups_of_workspace() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    workspace_id = await env.workspace(cny)
    other_workspace_id = await env.workspace(cny)
    wallet = await env.wallet(workspace_id, cny)
    other_wallet = await env.wallet(other_workspace_id, cny)
    income = await env.category(workspace_id)
    other_income = await env.category(other_workspace_id)
    expense_category = await env.category(workspace_id, CategoryType.EXPENSE)
    topup = await env.service.create_topup(
        workspace_id, wallet_id=wallet.id, category_id=income.id, legs=[leg(cny, "1")], occurred_at=None
    )
    await env.service.create_topup(
        other_workspace_id,
        wallet_id=other_wallet.id,
        category_id=other_income.id,
        legs=[leg(cny, "1")],
        occurred_at=None,
    )
    await env.transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=workspace_id,
            wallet_id=wallet.id,
            category_id=expense_category.id,
            legs=(leg(cny, "1"),),
            occurred_at=datetime(2026, 1, 1),
        )
    )

    items, total = await env.service.list_topups(
        workspace_id, wallet_id=None, category_id=None, date_from=None, date_to=None, limit=20, offset=0
    )

    assert total == 1
    assert [item.id for item in items] == [topup.id]


async def test_list_topups_rejects_inverted_date_range() -> None:
    env = Environment()

    with pytest.raises(ClientError):
        await env.service.list_topups(
            uuid4(),
            wallet_id=None,
            category_id=None,
            date_from=datetime(2026, 2, 1, tzinfo=UTC),
            date_to=datetime(2026, 1, 1, tzinfo=UTC),
            limit=20,
            offset=0,
        )


async def test_update_topup_replaces_legs_and_fields() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    rub = await env.currency("RUB")
    workspace_id = await env.workspace(cny)
    cny_wallet = await env.wallet(workspace_id, cny)
    rub_wallet = await env.wallet(workspace_id, rub)
    category = await env.category(workspace_id)
    topup = await env.service.create_topup(
        workspace_id, wallet_id=cny_wallet.id, category_id=category.id, legs=[leg(cny, "1")], occurred_at=None
    )

    before = datetime.now(UTC)
    updated = await env.service.update_topup(
        topup.id,
        workspace_id,
        wallet_id=rub_wallet.id,
        category_id=category.id,
        legs=[leg(cny, "780"), leg(rub, "10000")],
        occurred_at=None,
        comment="Новый",
    )

    assert updated.wallet_id == rub_wallet.id
    assert {item.currency_id for item in updated.legs} == {cny.id, rub.id}
    assert updated.comment == "Новый"
    assert updated.updated_at is not None
    assert before <= updated.updated_at <= datetime.now(UTC)


async def test_update_topup_applies_leg_rule_for_new_wallet() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    rub = await env.currency("RUB")
    workspace_id = await env.workspace(cny)
    cny_wallet = await env.wallet(workspace_id, cny)
    rub_wallet = await env.wallet(workspace_id, rub)
    category = await env.category(workspace_id)
    topup = await env.service.create_topup(
        workspace_id, wallet_id=cny_wallet.id, category_id=category.id, legs=[leg(cny, "1")], occurred_at=None
    )

    with pytest.raises(ClientError):
        await env.service.update_topup(
            topup.id,
            workspace_id,
            wallet_id=rub_wallet.id,
            category_id=category.id,
            legs=[leg(cny, "1")],
            occurred_at=None,
        )
    assert (await env.service.get_topup(topup.id, workspace_id)).wallet_id == cny_wallet.id


async def test_update_unknown_topup_raises_not_found() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    workspace_id = await env.workspace(cny)
    wallet = await env.wallet(workspace_id, cny)
    category = await env.category(workspace_id)

    with pytest.raises(NotFoundError):
        await env.service.update_topup(
            uuid4(), workspace_id, wallet_id=wallet.id, category_id=category.id, legs=[leg(cny, "1")], occurred_at=None
        )


async def test_delete_topup_removes_it() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    workspace_id = await env.workspace(cny)
    wallet = await env.wallet(workspace_id, cny)
    category = await env.category(workspace_id)
    topup = await env.service.create_topup(
        workspace_id, wallet_id=wallet.id, category_id=category.id, legs=[leg(cny, "1")], occurred_at=None
    )

    await env.service.delete_topup(topup.id, workspace_id)

    with pytest.raises(NotFoundError):
        await env.service.get_topup(topup.id, workspace_id)


async def test_delete_unknown_or_foreign_topup_raises_not_found() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    workspace_id = await env.workspace(cny)
    wallet = await env.wallet(workspace_id, cny)
    category = await env.category(workspace_id)
    topup = await env.service.create_topup(
        workspace_id, wallet_id=wallet.id, category_id=category.id, legs=[leg(cny, "1")], occurred_at=None
    )

    with pytest.raises(NotFoundError):
        await env.service.delete_topup(uuid4(), workspace_id)
    with pytest.raises(NotFoundError):
        await env.service.delete_topup(topup.id, uuid4())


async def test_topup_tags_lifecycle_validation_and_linked_protection() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    workspace_id = await env.workspace(cny)
    wallet = await env.wallet(workspace_id, cny)
    category = await env.category(workspace_id)

    created = await env.service.create_topup(
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        legs=[leg(cny, "10")],
        occurred_at=None,
        tags=["  Обмен ", "Наличные", "обмен"],
    )
    assert created.tags == ("обмен", "наличные")

    updated = await env.service.update_topup(
        created.id,
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        legs=[leg(cny, "10")],
        occurred_at=None,
        tags=["обмен"],
    )
    assert updated.tags == ("обмен",)

    cleared = await env.service.update_topup(
        created.id,
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        legs=[leg(cny, "10")],
        occurred_at=None,
    )
    assert cleared.tags == ()

    with pytest.raises(ClientError):
        await env.service.create_topup(
            workspace_id,
            wallet_id=wallet.id,
            category_id=category.id,
            legs=[leg(cny, "10")],
            occurred_at=None,
            tags=["#обмен"],
        )

    linked = await env.transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=workspace_id,
            wallet_id=wallet.id,
            category_id=category.id,
            legs=(leg(cny, "5"),),
            occurred_at=datetime(2026, 1, 10, 12),
            linked_expense_id=uuid4(),
            tags=("авто",),
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
    )
    with pytest.raises(ConflictError):
        await env.service.update_topup(
            linked.id,
            workspace_id,
            wallet_id=wallet.id,
            category_id=category.id,
            legs=[leg(cny, "5")],
            occurred_at=None,
            tags=["новый"],
        )


async def test_list_topups_supports_all_tag_filter_states() -> None:
    env = Environment()
    cny = await env.currency("CNY")
    workspace_id = await env.workspace(cny)
    wallet = await env.wallet(workspace_id, cny)
    category = await env.category(workspace_id)

    t1 = await env.service.create_topup(
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        legs=[leg(cny, "1")],
        occurred_at=None,
        tags=["обмен"],
    )
    t2 = await env.service.create_topup(
        workspace_id,
        wallet_id=wallet.id,
        category_id=category.id,
        legs=[leg(cny, "2")],
        occurred_at=None,
        tags=["бонус"],
    )
    t3 = await env.service.create_topup(
        workspace_id, wallet_id=wallet.id, category_id=category.id, legs=[leg(cny, "3")], occurred_at=None
    )

    base_kwargs = {"wallet_id": None, "category_id": None, "date_from": None, "date_to": None}
    items, total = await env.service.list_topups(
        workspace_id, **base_kwargs, tag_filter=TagFilter(tags=("обмен", "бонус")), limit=20, offset=0
    )
    assert total == 2 and {t.id for t in items} == {t1.id, t2.id}

    items, total = await env.service.list_topups(
        workspace_id, **base_kwargs, tag_filter=TagFilter(untagged=True), limit=20, offset=0
    )
    assert total == 1 and [t.id for t in items] == [t3.id]

    items, total = await env.service.list_topups(
        workspace_id, **base_kwargs, tag_filter=TagFilter(tags=("обмен",), untagged=True), limit=20, offset=0
    )
    assert total == 2 and {t.id for t in items} == {t1.id, t3.id}

    items, total = await env.service.list_topups(
        workspace_id, **base_kwargs, tag_filter=TagFilter(tags=(), untagged=False), limit=20, offset=0
    )
    assert total == 0 and items == []
