from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from core.entities import Category, CategoryType, Currency, Transaction, TransactionLeg, Wallet, Workspace
from core.entities.fixed_rate import FixedRate
from core.exceptions import ClientError, NotFoundError
from core.schemas.tags import TagFilter
from core.services.exchange_rate_history import ExchangeRateHistoryService
from tests.fakes import (
    InMemoryCategoryRepository,
    InMemoryCurrencyRepository,
    InMemoryTransactionRepository,
    InMemoryWalletRepository,
    InMemoryWorkspaceRepository,
)
from tests.fakes.fixed_rate_repository import InMemoryFixedRateRepository


class Environment:
    def __init__(self) -> None:
        self.categories = InMemoryCategoryRepository()
        self.currencies = InMemoryCurrencyRepository()
        self.transactions = InMemoryTransactionRepository(self.categories)
        self.wallets = InMemoryWalletRepository()
        self.workspaces = InMemoryWorkspaceRepository()
        self.fixed_rates = InMemoryFixedRateRepository(self.wallets)
        self.service = ExchangeRateHistoryService(self.transactions, self.fixed_rates, self.wallets, self.workspaces)
        self.workspace_id = uuid4()
        self.rub = Currency(id=uuid4(), code="RUB", name="Рубль", decimal_places=2)
        self.cny = Currency(id=uuid4(), code="CNY", name="Юань", decimal_places=2)

    async def setup(self) -> None:
        await self.currencies.upsert_many([self.rub, self.cny])
        self.workspaces.seed(
            Workspace(
                id=self.workspace_id,
                user_id=uuid4(),
                name="Тест",
                currency_id=self.rub.id,
                created_at=datetime(2026, 1, 1),
            )
        )
        self.wallet_id = (
            await self.wallets.add(
                Wallet(
                    id=uuid4(),
                    workspace_id=self.workspace_id,
                    name="CNY",
                    icon="wallet",
                    currency_id=self.cny.id,
                    created_at=datetime(2026, 1, 1),
                )
            )
        ).id
        self.income_id = (
            await self.categories.add(
                Category(
                    id=uuid4(),
                    workspace_id=self.workspace_id,
                    type=CategoryType.INCOME,
                    name="Пополнение",
                    icon="wallet",
                    created_at=datetime(2026, 1, 1),
                )
            )
        ).id
        self.expense_id = (
            await self.categories.add(
                Category(
                    id=uuid4(),
                    workspace_id=self.workspace_id,
                    type=CategoryType.EXPENSE,
                    name="Расход",
                    icon="wallet",
                    created_at=datetime(2026, 1, 1),
                )
            )
        ).id

    async def add_expense(self, occurred_at: datetime, *, wallet_id: UUID | None = None) -> None:
        await self.transactions.add(
            Transaction(
                id=uuid4(),
                workspace_id=self.workspace_id,
                wallet_id=wallet_id or self.wallet_id,
                category_id=self.expense_id,
                legs=(TransactionLeg(currency_id=self.cny.id, amount=Decimal("1")),),
                occurred_at=occurred_at,
                created_at=occurred_at,
            )
        )

    async def add_topup(
        self,
        rub: str,
        cny: str,
        occurred_at: datetime,
        *,
        exclude_from_analytics: bool = False,
        wallet_id: UUID | None = None,
        transaction_id: UUID | None = None,
        tags: tuple[str, ...] = (),
    ) -> None:
        await self.transactions.add(
            Transaction(
                id=transaction_id or uuid4(),
                workspace_id=self.workspace_id,
                wallet_id=wallet_id or self.wallet_id,
                category_id=self.income_id,
                legs=(
                    TransactionLeg(currency_id=self.rub.id, amount=Decimal(rub)),
                    TransactionLeg(currency_id=self.cny.id, amount=Decimal(cny)),
                ),
                occurred_at=occurred_at,
                exclude_from_analytics=exclude_from_analytics,
                tags=tags,
                created_at=occurred_at,
            )
        )

    async def history(self, date_from: datetime | None = None, date_to: datetime | None = None):
        return await self.service.get_history(
            self.workspace_id,
            base_currency_id=self.cny.id,
            date_from=date_from,
            date_to=date_to,
        )


async def test_daily_rates_are_simple_averages_and_sorted() -> None:
    env = Environment()
    await env.setup()
    await env.add_expense(datetime(2026, 1, 1, 10))
    await env.add_expense(datetime(2026, 1, 2, 10))
    await env.add_topup("140", "10", datetime(2026, 1, 2, 18))
    await env.add_topup("120", "10", datetime(2026, 1, 1, 12))
    await env.add_topup("100", "10", datetime(2026, 1, 2, 9))

    history = await env.history()

    assert history.base_currency_id == env.cny.id
    assert history.quote_currency_id == env.rub.id
    assert [(point.date.isoformat(), point.rate) for point in history.points] == [
        ("2026-01-01", Decimal("12.0000000000")),
        ("2026-01-02", Decimal("12.0000000000")),
    ]


async def test_wallet_rates_do_not_change_the_weight_of_individual_topups() -> None:
    env = Environment()
    await env.setup()
    second_wallet_id = uuid4()
    await env.wallets.add(
        Wallet(
            id=second_wallet_id,
            workspace_id=env.workspace_id,
            name="Второй",
            icon="wallet",
            currency_id=env.cny.id,
            created_at=datetime(2026, 1, 1),
        )
    )
    occurred_at = datetime(2026, 1, 1)
    await env.add_expense(occurred_at)
    await env.add_topup("100", "10", occurred_at)
    await env.add_topup("140", "10", occurred_at)
    await env.add_topup("180", "10", occurred_at, wallet_id=second_wallet_id)
    await env.add_topup("500", "10", occurred_at, wallet_id=second_wallet_id, exclude_from_analytics=True)

    history = await env.history()

    assert history.points[0].rate == Decimal("14.0000000000")
    assert {wallet: points[0].rate for wallet, points in history.wallet_points.items()} == {
        env.wallet_id: Decimal("12.0000000000"),
        second_wallet_id: Decimal("18.0000000000"),
    }


async def test_range_filters_samples_before_daily_aggregation() -> None:
    env = Environment()
    await env.setup()
    await env.add_expense(datetime(2026, 1, 1, 10))
    await env.add_expense(datetime(2026, 1, 2, 10))
    await env.add_topup("100", "10", datetime(2026, 1, 1, 12))
    await env.add_topup("140", "10", datetime(2026, 1, 2, 12))

    history = await env.history(datetime(2026, 1, 2), datetime(2026, 1, 2, 23, 59, 59))

    assert [(point.date.isoformat(), point.rate) for point in history.points] == [
        ("2026-01-02", Decimal("14.0000000000"))
    ]


async def test_rub_and_unrelated_currency_are_rejected() -> None:
    env = Environment()
    await env.setup()
    unrelated = Currency(id=uuid4(), code="USD", name="Доллар", decimal_places=2)
    await env.currencies.upsert_many([unrelated])

    for currency_id in (env.rub.id, unrelated.id, uuid4()):
        with pytest.raises(ClientError):
            await env.service.get_history(env.workspace_id, base_currency_id=currency_id, date_from=None, date_to=None)


async def test_missing_workspace_is_not_found() -> None:
    env = Environment()
    await env.setup()

    with pytest.raises(NotFoundError):
        await env.service.get_history(uuid4(), base_currency_id=env.cny.id, date_from=None, date_to=None)


async def test_other_workspace_topups_are_not_used() -> None:
    env = Environment()
    await env.setup()
    await env.add_topup("100", "10", datetime(2026, 1, 1))
    other_workspace_id = uuid4()
    env.workspaces.seed(
        Workspace(
            id=other_workspace_id,
            user_id=uuid4(),
            name="Другой",
            currency_id=env.rub.id,
            created_at=datetime(2026, 1, 1),
        )
    )
    await env.wallets.add(
        Wallet(
            id=uuid4(),
            workspace_id=other_workspace_id,
            currency_id=env.cny.id,
            name="Другой",
            icon="wallet",
            created_at=datetime(2026, 1, 1),
        )
    )

    history = await env.service.get_history(
        other_workspace_id, base_currency_id=env.cny.id, date_from=None, date_to=None
    )

    assert history.points == ()
    assert history.wallet_points == {}


async def test_history_excludes_flagged_topups_unless_requested() -> None:
    env = Environment()
    await env.setup()
    await env.add_expense(datetime(2026, 1, 1, 10))
    await env.add_topup("100", "10", datetime(2026, 1, 1), exclude_from_analytics=True)
    assert (await env.history()).points == ()
    history = await env.service.get_history(
        env.workspace_id,
        base_currency_id=env.cny.id,
        date_from=None,
        date_to=None,
        include_excluded=True,
    )
    assert len(history.points) == 1
    assert history.points[0].rate == Decimal("10.0000000000")


async def test_cross_rate_uses_prior_state_and_each_event_without_looking_ahead() -> None:
    env = Environment()
    await env.setup()
    await env.add_expense(datetime(2026, 1, 2, 10))
    await env.add_expense(datetime(2026, 1, 4, 10))
    target_id = uuid4()
    await env.add_topup("600", "10", datetime(2026, 1, 2, 12))
    await env.add_topup("800", "10", datetime(2026, 1, 4, 10))
    for occurred_at, rate in (
        (datetime(2026, 1, 1, 15), "4"),
        (datetime(2026, 1, 3, 8), "5"),
        (datetime(2026, 1, 5, 12), "2"),
    ):
        await env.fixed_rates.add(
            FixedRate(
                id=uuid4(),
                wallet_id=env.wallet_id,
                target_currency_id=target_id,
                rate=Decimal(rate),
                occurred_at=occurred_at,
            )
        )

    history = await env.service.get_history(
        env.workspace_id,
        base_currency_id=target_id,
        date_from=datetime(2026, 1, 3),
        date_to=datetime(2026, 1, 4, 10),
    )
    assert history.quote_currency_id == env.rub.id
    assert [(point.date.isoformat(), point.rate) for point in history.points] == [
        ("2026-01-03", Decimal("12")),
        ("2026-01-04", Decimal("16")),
    ]
    assert history.wallet_points == {env.wallet_id: history.points}

    historical = await env.service.get_history(
        env.workspace_id,
        base_currency_id=target_id,
        date_from=None,
        date_to=datetime(2026, 1, 2, 11),
    )
    assert historical.points == ()


async def test_cross_rate_chooses_last_uuids_at_same_timestamp_and_weights_it_once() -> None:
    env = Environment()
    await env.setup()
    target_id = uuid4()
    same_time = datetime(2026, 1, 15, 9)
    await env.add_expense(same_time)
    later = datetime(2026, 1, 15, 12)
    first_topup_id, last_topup_id = sorted((uuid4(), uuid4()))
    first_rate_id, last_rate_id = sorted((uuid4(), uuid4()))
    await env.add_topup("100", "10", same_time, transaction_id=last_topup_id)
    await env.add_topup("300", "10", same_time, transaction_id=first_topup_id)
    await env.add_topup("250", "10", later, exclude_from_analytics=True)
    for rate_id, time, rate in (
        (last_rate_id, same_time, "5"),
        (first_rate_id, same_time, "4"),
        (uuid4(), later, "2"),
    ):
        await env.fixed_rates.add(
            FixedRate(
                id=rate_id, wallet_id=env.wallet_id, target_currency_id=target_id, rate=Decimal(rate), occurred_at=time
            )
        )

    hidden = await env.service.get_history(env.workspace_id, base_currency_id=target_id, date_from=None, date_to=None)
    assert [point.rate for point in hidden.points] == [Decimal("3.5")]
    visible = await env.service.get_history(
        env.workspace_id, base_currency_id=target_id, date_from=None, date_to=None, include_excluded=True
    )
    assert [point.rate for point in visible.points] == [Decimal("7.25")]


async def test_rate_history_filters_by_tags_untagged_empty_and_isolates_shared_and_rate_only() -> None:
    env = Environment()
    env.transactions = InMemoryTransactionRepository(env.categories, env.wallets)
    env.wallets.bind(transactions=env.transactions)
    env.service = ExchangeRateHistoryService(env.transactions, env.fixed_rates, env.wallets, env.workspaces)
    await env.setup()

    other_ws = uuid4()
    env.workspaces.seed(
        Workspace(
            id=other_ws,
            user_id=uuid4(),
            name="Другой",
            currency_id=env.rub.id,
            created_at=datetime(2026, 1, 1),
        )
    )
    other_income = (
        await env.categories.add(
            Category(
                id=uuid4(),
                workspace_id=other_ws,
                type=CategoryType.INCOME,
                name="Пополнение B",
                icon="wallet",
                created_at=datetime(2026, 1, 1),
            )
        )
    ).id
    await env.wallets.attach(env.wallet_id, other_ws, auto_topup_category_id=None)

    await env.add_expense(datetime(2026, 1, 1))
    await env.add_expense(datetime(2026, 1, 20))
    await env.add_topup("100", "10", datetime(2026, 1, 5), tags=("обмен",))
    await env.add_topup("200", "10", datetime(2026, 1, 6), tags=("возврат",))
    await env.add_topup("150", "10", datetime(2026, 1, 7), tags=())
    # Пополнение другого воркспейса в общем кошельке
    await env.transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=other_ws,
            wallet_id=env.wallet_id,
            category_id=other_income,
            legs=(
                TransactionLeg(currency_id=env.rub.id, amount=Decimal("300")),
                TransactionLeg(currency_id=env.cny.id, amount=Decimal("10")),
            ),
            occurred_at=datetime(2026, 1, 8),
            tags=("секрет",),
            created_at=datetime(2026, 1, 8),
        )
    )
    # Отвязанная запись is_rate_only
    rate_only_ws = uuid4()
    rate_only_inc = (
        await env.categories.add(
            Category(
                id=uuid4(),
                workspace_id=rate_only_ws,
                type=CategoryType.INCOME,
                name="Отвязанный",
                icon="wallet",
                created_at=datetime(2026, 1, 1),
            )
        )
    ).id
    await env.transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=rate_only_ws,
            wallet_id=env.wallet_id,
            category_id=rate_only_inc,
            legs=(
                TransactionLeg(currency_id=env.rub.id, amount=Decimal("400")),
                TransactionLeg(currency_id=env.cny.id, amount=Decimal("10")),
            ),
            occurred_at=datetime(2026, 1, 9),
            tags=("скрытый",),
            created_at=datetime(2026, 1, 9),
        )
    )
    await env.transactions.retain_topups_as_rate_only(rate_only_ws, {env.wallet_id})

    # Без тегового фильтра видны все 5 точек (вкл. общий воркспейс и is_rate_only)
    full = await env.service.get_history(env.workspace_id, base_currency_id=env.cny.id, date_from=None, date_to=None)
    assert len(full.points) == 5

    # Активный фильтр по тегу отбирает только локальные записи текущего воркспейса
    by_tag = await env.service.get_history(
        env.workspace_id,
        base_currency_id=env.cny.id,
        date_from=None,
        date_to=None,
        tag_filter=TagFilter(tags=("обмен",)),
    )
    assert [(p.date.isoformat(), p.rate) for p in by_tag.points] == [("2026-01-05", Decimal("10"))]

    # Чужой тег и is_rate_only не попадают
    foreign = await env.service.get_history(
        env.workspace_id,
        base_currency_id=env.cny.id,
        date_from=None,
        date_to=None,
        tag_filter=TagFilter(tags=("секрет",)),
    )
    assert foreign.points == ()
    assert foreign.wallet_points == {}

    # untagged=True не захватывает is_rate_only (у которых tags=())
    untagged = await env.service.get_history(
        env.workspace_id,
        base_currency_id=env.cny.id,
        date_from=None,
        date_to=None,
        tag_filter=TagFilter(untagged=True),
    )
    assert [(p.date.isoformat(), p.rate) for p in untagged.points] == [("2026-01-07", Decimal("15"))]

    # Пустой выбор -> пустой результат
    empty = await env.service.get_history(
        env.workspace_id,
        base_currency_id=env.cny.id,
        date_from=None,
        date_to=None,
        tag_filter=TagFilter(tags=(), untagged=False),
    )
    assert empty.points == ()
    assert empty.wallet_points == {}


async def test_cross_rate_with_fixed_rates_respects_tag_filter_on_baseline() -> None:
    env = Environment()
    await env.setup()
    target_id = uuid4()
    await env.add_expense(datetime(2026, 1, 1))
    await env.add_expense(datetime(2026, 1, 20))
    await env.add_topup("100", "1", datetime(2026, 1, 2, 10), tags=("карта",))
    await env.add_topup("200", "1", datetime(2026, 1, 4, 10), tags=("прочее",))
    await env.fixed_rates.add(
        FixedRate(
            id=uuid4(),
            wallet_id=env.wallet_id,
            target_currency_id=target_id,
            rate=Decimal("5"),
            occurred_at=datetime(2026, 1, 10, 12),
        )
    )

    filtered = await env.service.get_history(
        env.workspace_id,
        base_currency_id=target_id,
        date_from=datetime(2026, 1, 5),
        date_to=None,
        tag_filter=TagFilter(tags=("карта",)),
    )
    assert [(p.date.isoformat(), p.rate) for p in filtered.points] == [("2026-01-10", Decimal("20"))]

    # При отсутствии подходящих пополнений кошелёк не порождает точек даже при наличии fixed_rates
    no_match = await env.service.get_history(
        env.workspace_id,
        base_currency_id=target_id,
        date_from=datetime(2026, 1, 5),
        date_to=None,
        tag_filter=TagFilter(tags=("неизвестный",)),
    )
    assert no_match.points == ()
    assert no_match.wallet_points == {}
