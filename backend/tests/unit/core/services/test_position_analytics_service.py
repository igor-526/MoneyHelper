from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from core.entities import (
    Category,
    CategoryType,
    Currency,
    ExpensePosition,
    Product,
    ProductGroup,
    Transaction,
    TransactionLeg,
    Wallet,
    Workspace,
)
from core.exceptions import ClientError, NotFoundError
from core.schemas import TagFilter
from core.schemas.api import PositionAnalyticsOut
from core.services import AnalyticsService, PositionAnalyticsService, RateAveragingService
from tests.fakes import (
    InMemoryCategoryRepository,
    InMemoryCurrencyRepository,
    InMemoryExpensePositionRepository,
    InMemoryProductCatalog,
    InMemoryProductGroupRepository,
    InMemoryTransactionRepository,
    InMemoryWalletRepository,
    InMemoryWorkspaceRepository,
)

IN_RANGE = datetime(2026, 1, 15)
CREATED = datetime(2026, 1, 1, tzinfo=UTC)


class Environment:
    def __init__(self) -> None:
        self.categories = InMemoryCategoryRepository()
        self.currencies = InMemoryCurrencyRepository()
        self.wallets = InMemoryWalletRepository()
        self.workspaces = InMemoryWorkspaceRepository()
        self.transactions = InMemoryTransactionRepository(self.categories)
        self.catalog = InMemoryProductCatalog()
        self.groups = InMemoryProductGroupRepository(self.catalog)
        self.positions = InMemoryExpensePositionRepository(self.transactions, self.categories, self.wallets)
        self.service = PositionAnalyticsService(
            self.positions,
            self.groups,
            self.currencies,
            self.wallets,
            self.workspaces,
            RateAveragingService(self.transactions),
        )
        self.analytics = AnalyticsService(
            self.transactions, self.currencies, self.wallets, self.workspaces, RateAveragingService(self.transactions)
        )

    async def setup(self) -> None:
        self.rub = Currency(id=uuid4(), code="RUB", name="RUB", decimal_places=2)
        self.cny = Currency(id=uuid4(), code="CNY", name="CNY", decimal_places=2)
        await self.currencies.upsert_many([self.rub, self.cny])
        self.user_id = uuid4()
        self.workspace_id = uuid4()
        self.workspaces.seed(
            Workspace(
                id=self.workspace_id, user_id=self.user_id, created_at=IN_RANGE, name="Т", currency_id=self.rub.id
            )
        )
        self.wallet_id = (
            await self.wallets.add(
                Wallet(
                    id=uuid4(),
                    workspace_id=self.workspace_id,
                    name="К",
                    icon="wallet",
                    currency_id=self.rub.id,
                    created_at=IN_RANGE,
                )
            )
        ).id
        self.cny_wallet_id = (
            await self.wallets.add(
                Wallet(
                    id=uuid4(),
                    workspace_id=self.workspace_id,
                    name="CNY",
                    icon="wallet",
                    currency_id=self.cny.id,
                    created_at=IN_RANGE,
                )
            )
        ).id
        self.income = await self._category(CategoryType.INCOME)
        self.expense = await self._category(CategoryType.EXPENSE)
        self.milk = self._product("Молоко")
        self.bread = self._product("Хлеб")

    async def _category(self, type: CategoryType) -> UUID:
        category = Category(
            id=uuid4(),
            workspace_id=self.workspace_id,
            type=type,
            name=f"К {uuid4()}",
            icon="wallet",
            created_at=IN_RANGE,
        )
        return (await self.categories.add(category)).id

    def _product(self, name: str) -> Product:
        return self.catalog.add_product(
            Product(id=uuid4(), workspace_id=self.workspace_id, name=name, created_at=CREATED)
        )

    def _group(self, name: str) -> ProductGroup:
        return self.catalog.add_group(
            ProductGroup(id=uuid4(), workspace_id=self.workspace_id, name=name, created_at=CREATED)
        )

    async def add_expense(
        self,
        product: Product,
        *,
        amount: str,
        quantity: str = "1",
        unit: str | None = "шт",
        wallet_id: UUID | None = None,
        category_id: UUID | None = None,
        occurred_at: datetime = IN_RANGE,
        tags: tuple[str, ...] = (),
        exclude: bool = False,
        total: str | None = None,
        extra_positions: tuple[tuple[Product, str, str, str | None], ...] = (),
    ) -> UUID:
        wallet_id = wallet_id or self.wallet_id
        wallet_currency = self.cny.id if wallet_id == self.cny_wallet_id else self.rub.id
        transaction = await self.transactions.add(
            Transaction(
                id=uuid4(),
                workspace_id=self.workspace_id,
                wallet_id=wallet_id,
                category_id=category_id or self.expense,
                legs=(TransactionLeg(currency_id=wallet_currency, amount=Decimal(total or amount)),),
                occurred_at=occurred_at,
                tags=tags,
                exclude_from_analytics=exclude,
                created_at=occurred_at,
            )
        )
        rows = ((product, amount, quantity, unit), *extra_positions)
        positions = []
        product_ids = {}
        for item, item_amount, item_quantity, item_unit in rows:
            positions.append(
                ExpensePosition(
                    name=item.name, quantity=Decimal(item_quantity), unit=item_unit, amount=Decimal(item_amount)
                )
            )
            product_ids[item.name] = item.id
            self.positions.products[(self.workspace_id, item.name)] = item.id
        await self.positions.replace(transaction.id, product_ids, (), positions)
        return transaction.id

    async def add_wallet(self, currency: Currency) -> UUID:
        wallet = Wallet(
            id=uuid4(),
            workspace_id=self.workspace_id,
            name="Другой",
            icon="wallet",
            currency_id=currency.id,
            created_at=IN_RANGE,
        )
        return (await self.wallets.add(wallet)).id

    async def get(self, **kwargs: object):
        params: dict[str, object] = {
            "product_ids": [self.milk.id],
            "group_ids": [],
            "mode": "sum",
            "unit_kind": None,
            "display_currency_id": None,
            "date_from": None,
            "date_to": None,
            "include_excluded": False,
            "wallet_ids": None,
            "category_ids": None,
            "tag_filter": None,
        }
        params.update(kwargs)
        return await self.service.get_positions(self.workspace_id, **params)  # type: ignore[arg-type]


async def test_empty_selection_is_rejected() -> None:
    env = Environment()
    await env.setup()
    with pytest.raises(ClientError):
        await env.get(product_ids=[], group_ids=[])


async def test_sum_uses_positions_not_expense_amount() -> None:
    env = Environment()
    await env.setup()
    await env.add_expense(env.milk, amount="40", extra_positions=((env.bread, "30", "1", "шт"),))
    result = await env.get()
    assert result.buckets is not None
    assert result.buckets[0].expense == Decimal("40.00")


async def test_group_expansion_counts_product_once() -> None:
    env = Environment()
    await env.setup()
    dairy = env._group("Молочное")
    breakfast = env._group("Завтрак")
    nested = env._group("Напитки")
    env.catalog.group_links.update({(dairy.id, nested.id)})
    env.catalog.product_links.update({(nested.id, env.milk.id), (breakfast.id, env.milk.id)})
    await env.add_expense(env.milk, amount="50")
    result = await env.get(product_ids=[env.milk.id], group_ids=[dairy.id, breakfast.id])
    assert result.buckets is not None
    assert result.buckets[0].expense == Decimal("50.00")


async def test_price_combines_grams_and_kilograms() -> None:
    env = Environment()
    await env.setup()
    await env.add_expense(env.milk, amount="100", quantity="500", unit="г")
    await env.add_expense(env.milk, amount="180", quantity="1", unit="кг")
    result = await env.get(mode="price")
    assert result.unit_kind == "кг"
    assert result.points is not None
    assert result.points[0].price == Decimal("186.67")
    assert result.points[0].quantity == Decimal("1.5")


async def test_default_unit_kind_is_most_frequent() -> None:
    env = Environment()
    await env.setup()
    await env.add_expense(env.milk, amount="10", unit="л")
    await env.add_expense(env.milk, amount="11", unit="л")
    await env.add_expense(env.milk, amount="12", unit="л")
    await env.add_expense(env.milk, amount="13", unit="шт")
    await env.add_expense(env.milk, amount="14", unit="шт")
    result = await env.get(mode="price")
    assert result.unit_kind == "л"
    assert result.available_unit_kinds is not None
    assert {item.unit_kind: item.position_count for item in result.available_unit_kinds} == {"л": 3, "шт": 2}
    assert result.unpriced_other_unit == 2


async def test_unpriced_positions_and_zero_amount() -> None:
    env = Environment()
    await env.setup()
    await env.add_expense(env.milk, amount="0", unit="кг")
    await env.add_expense(env.milk, amount="20", unit=None)
    summed = await env.get(mode="sum")
    priced = await env.get(mode="price")
    assert summed.buckets is not None
    assert summed.buckets[0].expense == Decimal("20.00")
    assert priced.unpriced_without_unit == 1
    assert priced.points is not None
    assert priced.points[0].price == Decimal("0.00")


async def test_include_excluded_follows_analytics_flag() -> None:
    env = Environment()
    await env.setup()
    await env.add_expense(env.milk, amount="10")
    await env.add_expense(env.milk, amount="20", exclude=True)
    hidden = await env.get()
    shown = await env.get(include_excluded=True)
    assert hidden.buckets is not None
    assert shown.buckets is not None
    assert hidden.buckets[0].expense == Decimal("10.00")
    assert shown.buckets[0].expense == Decimal("30.00")


async def test_filters_match_existing_analytics_selection() -> None:
    env = Environment()
    await env.setup()
    other = await env._category(CategoryType.EXPENSE)
    await env.add_expense(env.milk, amount="10", tags=("кафе",))
    await env.add_expense(env.milk, amount="20", category_id=other, tags=("кафе",))
    await env.add_expense(env.milk, amount="30", tags=("еда",))
    tag_filter = TagFilter.from_query(["кафе"], False)
    _, buckets, _ = await env.analytics.get_analytics(
        env.workspace_id,
        display_currency_id=None,
        date_from=None,
        date_to=None,
        group_by="day",
        wallet_id=None,
        category_id=None,
        currency_id=None,
        type=CategoryType.EXPENSE,
        wallet_ids=[env.wallet_id],
        category_ids=[env.expense],
        include_excluded=False,
        tag_filter=tag_filter,
    )
    positions = await env.get(wallet_ids=[env.wallet_id], category_ids=[env.expense], tag_filter=tag_filter)
    assert buckets[0][2] == Decimal("10.00")
    assert positions.buckets is not None
    assert positions.buckets[0].expense == Decimal("10.00")


async def test_missing_ids_and_foreign_workspace() -> None:
    env = Environment()
    await env.setup()
    missing = uuid4()
    await env.add_expense(env.milk, amount="15")
    result = await env.get(product_ids=[env.milk.id, missing], group_ids=[uuid4()])
    assert missing in result.missing_ids
    assert result.buckets is not None
    with pytest.raises(NotFoundError):
        await env.service.get_positions(
            uuid4(),
            product_ids=[env.milk.id],
            group_ids=[],
            mode="sum",
            unit_kind=None,
            display_currency_id=None,
            date_from=None,
            date_to=None,
            include_excluded=False,
            wallet_ids=None,
            category_ids=None,
            tag_filter=None,
        )


async def test_currency_conversion_and_unconverted() -> None:
    env = Environment()
    await env.setup()
    await env.transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=env.workspace_id,
            wallet_id=env.cny_wallet_id,
            category_id=env.income,
            legs=(
                TransactionLeg(currency_id=env.rub.id, amount=Decimal("1000")),
                TransactionLeg(currency_id=env.cny.id, amount=Decimal("100")),
            ),
            occurred_at=IN_RANGE,
            created_at=IN_RANGE,
        )
    )
    await env.add_expense(env.milk, amount="10", wallet_id=env.cny_wallet_id)
    converted = await env.get()
    assert converted.buckets is not None
    assert converted.buckets[0].expense == Decimal("100.00")

    usd = Currency(id=uuid4(), code="USD", name="USD", decimal_places=2)
    await env.currencies.upsert_many([usd])
    usd_wallet = (
        await env.wallets.add(
            Wallet(
                id=uuid4(),
                workspace_id=env.workspace_id,
                name="USD",
                icon="wallet",
                currency_id=usd.id,
                created_at=IN_RANGE,
            )
        )
    ).id
    transaction = await env.transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=env.workspace_id,
            wallet_id=usd_wallet,
            category_id=env.expense,
            legs=(TransactionLeg(currency_id=usd.id, amount=Decimal("5")),),
            occurred_at=IN_RANGE,
            created_at=IN_RANGE,
        )
    )
    await env.positions.replace(
        transaction.id,
        {env.milk.name: env.milk.id},
        (),
        (ExpensePosition(name=env.milk.name, quantity=Decimal("1"), unit="шт", amount=Decimal("5")),),
    )
    mixed = await env.get()
    assert usd.id in mixed.unconverted_currencies


async def test_sum_ignores_expense_total_and_keeps_zero_positions() -> None:
    env = Environment()
    await env.setup()
    await env.add_expense(env.milk, amount="40", total="100")
    await env.add_expense(env.milk, amount="0", total="50", occurred_at=IN_RANGE + timedelta(days=1))
    result = await env.get()
    assert result.buckets is not None
    assert [(bucket.group_key, bucket.expense, bucket.income) for bucket in result.buckets] == [
        (IN_RANGE.date(), Decimal("40.00"), Decimal("0.00")),
        ((IN_RANGE + timedelta(days=1)).date(), Decimal("0.00"), Decimal("0.00")),
    ]


async def test_product_without_purchases_and_deleted_group() -> None:
    env = Environment()
    await env.setup()
    deleted = uuid4()
    result = await env.get(group_ids=[deleted, deleted], mode="price")
    assert result.missing_ids == [deleted]
    assert result.points == []
    assert result.totals is None


async def test_each_analytics_filter_narrows_positions() -> None:
    env = Environment()
    await env.setup()
    other_wallet = await env.add_wallet(env.rub)
    other_category = await env._category(CategoryType.EXPENSE)
    later = IN_RANGE + timedelta(days=2)
    await env.add_expense(env.milk, amount="1")
    await env.add_expense(env.milk, amount="2", wallet_id=other_wallet)
    await env.add_expense(env.milk, amount="4", category_id=other_category)
    await env.add_expense(env.milk, amount="8", tags=("отпуск",))
    await env.add_expense(env.milk, amount="16", occurred_at=later)
    await env.add_expense(env.milk, amount="32", exclude=True)

    def total(result: PositionAnalyticsOut) -> Decimal:
        assert result.buckets is not None
        return sum((bucket.expense for bucket in result.buckets), Decimal("0"))

    assert total(await env.get()) == 31
    assert total(await env.get(wallet_ids=[other_wallet])) == 2
    assert total(await env.get(wallet_ids=[other_wallet, env.wallet_id])) == 31
    assert total(await env.get(wallet_ids=[])) == 0
    assert total(await env.get(category_ids=[other_category])) == 4
    assert total(await env.get(tag_filter=TagFilter(tags=("отпуск",)))) == 8
    assert total(await env.get(tag_filter=TagFilter(untagged=True))) == 23
    assert total(await env.get(date_from=later)) == 16
    assert total(await env.get(date_to=IN_RANGE)) == 15
    assert total(await env.get(include_excluded=True)) == 63
    assert total(await env.get(wallet_ids=[env.wallet_id], category_ids=[env.expense], date_to=IN_RANGE)) == 9


async def test_price_totals_for_period() -> None:
    env = Environment()
    await env.setup()
    second = IN_RANGE + timedelta(days=2)
    third = IN_RANGE + timedelta(days=5)
    await env.add_expense(env.milk, amount="100")
    single = await env.get(mode="price")
    assert single.totals is not None
    assert single.totals.change_percent is None
    assert single.totals.avg_price == Decimal("100.00")

    await env.add_expense(env.milk, amount="400", quantity="2", occurred_at=second)
    await env.add_expense(env.milk, amount="80", occurred_at=third)
    result = await env.get(mode="price")
    assert result.points is not None
    assert [point.date for point in result.points] == [IN_RANGE.date(), second.date(), third.date()]
    assert result.points[1].amount == Decimal("400.00")
    assert result.points[1].quantity == Decimal("2")
    assert result.points[1].position_count == 1
    totals = result.totals
    assert totals is not None
    assert (totals.min_price, totals.min_date) == (Decimal("80.00"), third.date())
    assert (totals.max_price, totals.max_date) == (Decimal("200.00"), second.date())
    assert totals.avg_price == Decimal("145.00")
    assert totals.last_price == Decimal("80.00")
    assert totals.change_percent == Decimal("-20.00")


async def test_positions_converted_by_average_rate_ignoring_filters() -> None:
    env = Environment()
    await env.setup()
    await env.transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=env.workspace_id,
            wallet_id=env.cny_wallet_id,
            category_id=env.income,
            legs=(
                TransactionLeg(currency_id=env.rub.id, amount=Decimal("1000")),
                TransactionLeg(currency_id=env.cny.id, amount=Decimal("300")),
            ),
            occurred_at=IN_RANGE,
            created_at=IN_RANGE,
        )
    )
    for _ in range(3):
        await env.add_expense(env.milk, amount="1", wallet_id=env.cny_wallet_id)
    summed = await env.get(category_ids=[env.expense])
    assert summed.buckets is not None
    assert summed.buckets[0].expense == Decimal("10.00")
    priced = await env.get(mode="price", category_ids=[env.expense])
    assert priced.points is not None
    assert priced.points[0].price == Decimal("3.33")
    assert priced.points[0].amount == Decimal("10.00")
    assert priced.unconverted_currencies == []


async def test_legacy_unit_can_be_selected() -> None:
    env = Environment()
    await env.setup()
    await env.add_expense(env.milk, amount="10", unit="л")
    await env.add_expense(env.milk, amount="30", unit="старая мера")
    result = await env.get(mode="price", unit_kind="старая мера")
    assert result.unit_kind == "старая мера"
    assert result.points is not None
    assert result.points[0].price == Decimal("30.00")


async def test_very_large_unit_price_is_returned() -> None:
    env = Environment()
    await env.setup()
    await env.add_expense(env.milk, amount="1000000000000000", unit="мкг")
    result = await env.get(mode="price")
    assert result.points is not None
    assert result.points[0].price == Decimal("1000000000000000000000000.00")


async def test_invalid_range_and_display_currency() -> None:
    env = Environment()
    await env.setup()
    with pytest.raises(ClientError):
        await env.get(date_from=IN_RANGE, date_to=IN_RANGE - timedelta(days=1))
    with pytest.raises(ClientError):
        await env.get(display_currency_id=uuid4())
