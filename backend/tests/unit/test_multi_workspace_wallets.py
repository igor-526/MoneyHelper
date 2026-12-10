from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from core.entities import Category, CategoryType, Currency, Transaction, TransactionLeg, Workspace
from core.exceptions import ClientError, ConflictError, NotFoundError
from core.services.analytics import AnalyticsService
from core.services.exchange_rate_history import ExchangeRateHistoryService
from core.services.fixed_rate import FixedRateService
from core.services.operation_equivalent import ExpenseEquivalent
from core.services.wallet import DELETE_CONFLICT_MESSAGE, WalletService
from core.services.wallet_rate import WalletRateService
from core.services.workspace import WorkspaceService
from tests.fakes import (
    FixedClock,
    InMemoryCategoryRepository,
    InMemoryCurrencyRepository,
    InMemoryTransactionRepository,
    InMemoryWalletRepository,
    InMemoryWorkspaceRepository,
    SequentialIdGenerator,
)
from tests.fakes.fixed_rate_repository import InMemoryFixedRateRepository

NOW = datetime(2026, 12, 1, tzinfo=UTC)


class MultiWorkspaceEnv:
    def __init__(self) -> None:
        self.categories = InMemoryCategoryRepository()
        self.currencies = InMemoryCurrencyRepository()
        self.workspaces = InMemoryWorkspaceRepository()
        self.wallets = InMemoryWalletRepository(workspaces=self.workspaces)
        self.transactions = InMemoryTransactionRepository(self.categories, wallets=self.wallets)
        self.fixed_rates = InMemoryFixedRateRepository(self.wallets)
        self.wallets.bind(transactions=self.transactions, fixed_rates=self.fixed_rates)
        self.workspaces.bind_wallets(self.wallets)
        self.clock = FixedClock(NOW)
        self.ids = SequentialIdGenerator()

        self.wallet_service = WalletService(
            self.wallets,
            self.currencies,
            [self.transactions, self.fixed_rates],
            self.clock,
            self.ids,
            self.categories,
            self.workspaces,
        )
        self.workspace_service = WorkspaceService(self.workspaces, self.currencies, self.wallets, self.clock, self.ids)
        self.analytics = AnalyticsService(self.transactions, self.currencies, self.wallets, self.workspaces)
        self.wallet_rate = WalletRateService(self.wallets, self.workspaces, self.transactions)
        self.rate_history = ExchangeRateHistoryService(
            self.transactions, self.fixed_rates, self.wallets, self.workspaces
        )
        self.fixed_rate_service = FixedRateService(
            self.fixed_rates, self.wallets, self.workspaces, self.currencies, self.ids
        )
        self.equivalents = ExpenseEquivalent(self.transactions)

        self.rub = Currency(id=uuid4(), code="RUB", name="Рубль", decimal_places=2)
        self.cny = Currency(id=uuid4(), code="CNY", name="Юань", decimal_places=2)
        self.usd = Currency(id=uuid4(), code="USD", name="Доллар", decimal_places=2)
        self.eur = Currency(id=uuid4(), code="EUR", name="Евро", decimal_places=2)
        self.owner_id = uuid4()
        self.other_user_id = uuid4()

    async def setup(self) -> None:
        await self.currencies.upsert_many([self.rub, self.cny, self.usd, self.eur])
        self.ws1 = self._make_ws(self.owner_id, self.rub.id, "Поездка 1")
        self.ws2 = self._make_ws(self.owner_id, self.rub.id, "Поездка 2")
        self.ws3 = self._make_ws(self.owner_id, self.rub.id, "Поездка 3")
        self.ws_usd = self._make_ws(self.owner_id, self.usd.id, "USD воркспейс")
        self.ws_other = self._make_ws(self.other_user_id, self.rub.id, "Чужой")

    def _make_ws(self, user_id: UUID, currency_id: UUID, name: str) -> UUID:
        ws = Workspace(id=uuid4(), user_id=user_id, name=name, currency_id=currency_id, created_at=NOW)
        self.workspaces.seed(ws)
        return ws.id

    async def make_category(self, workspace_id: UUID, type: CategoryType, name: str | None = None) -> UUID:
        cat = Category(
            id=uuid4(),
            workspace_id=workspace_id,
            type=type,
            name=name or f"{type.value}-{uuid4()}",
            icon="wallet",
            created_at=NOW,
        )
        return (await self.categories.add(cat)).id

    async def add_topup(
        self,
        workspace_id: UUID,
        wallet_id: UUID,
        category_id: UUID,
        rub: str,
        cny: str,
        occurred_at: datetime,
        *,
        exclude_from_analytics: bool = False,
        linked_expense_id: UUID | None = None,
    ) -> Transaction:
        tx = Transaction(
            id=uuid4(),
            workspace_id=workspace_id,
            wallet_id=wallet_id,
            category_id=category_id,
            legs=(
                TransactionLeg(currency_id=self.rub.id, amount=Decimal(rub)),
                TransactionLeg(currency_id=self.cny.id, amount=Decimal(cny)),
            ),
            occurred_at=occurred_at,
            exclude_from_analytics=exclude_from_analytics,
            linked_expense_id=linked_expense_id,
            created_at=occurred_at,
        )
        return await self.transactions.add(tx)

    async def add_expense(
        self,
        workspace_id: UUID,
        wallet_id: UUID,
        category_id: UUID,
        currency_id: UUID,
        amount: str,
        occurred_at: datetime,
        *,
        exclude_from_analytics: bool = False,
    ) -> Transaction:
        tx = Transaction(
            id=uuid4(),
            workspace_id=workspace_id,
            wallet_id=wallet_id,
            category_id=category_id,
            legs=(TransactionLeg(currency_id=currency_id, amount=Decimal(amount)),),
            occurred_at=occurred_at,
            exclude_from_analytics=exclude_from_analytics,
            created_at=occurred_at,
        )
        return await self.transactions.add(tx)


async def test_attach_wallet_available_deduplication_and_local_category() -> None:
    env = MultiWorkspaceEnv()
    await env.setup()
    inc1 = await env.make_category(env.ws1, CategoryType.INCOME, "Доход 1")
    inc2 = await env.make_category(env.ws2, CategoryType.INCOME, "Доход 2")
    exp2 = await env.make_category(env.ws2, CategoryType.EXPENSE, "Расход 2")

    wallet = await env.wallet_service.create_wallet(
        env.ws1, name="Alipay", icon="wallet", currency_id=env.cny.id, auto_topup_category_id=inc1
    )
    assert wallet.workspace_count == 1
    assert wallet.auto_topup_category_id == inc1

    # Подключаем к ws2 без категории — исходная категория не копируется
    attached2 = await env.wallet_service.attach_wallet(wallet.id, env.ws2)
    assert attached2.id == wallet.id
    assert attached2.workspace_count == 2
    assert attached2.auto_topup_category_id is None

    # Для ws3 кошелёк в двух других воркспейсах встречается в /available ровно один раз
    available, total = await env.wallet_service.list_available_wallets(env.ws3, limit=20, offset=0)
    assert total == 1
    assert [item.id for item in available] == [wallet.id]
    assert available[0].auto_topup_category_id is None
    assert available[0].workspace_count == 2

    # Для ws_usd (другая основная валюта) и ws_other (чужой пользователь) список пуст
    assert await env.wallet_service.list_available_wallets(env.ws_usd, limit=20, offset=0) == ([], 0)
    assert await env.wallet_service.list_available_wallets(env.ws_other, limit=20, offset=0) == ([], 0)

    # Ошибки подключения
    with pytest.raises(ConflictError):
        await env.wallet_service.attach_wallet(wallet.id, env.ws2)
    with pytest.raises(ConflictError):
        await env.wallet_service.attach_wallet(wallet.id, env.ws_usd)
    with pytest.raises(NotFoundError):
        await env.wallet_service.attach_wallet(wallet.id, env.ws_other)
    with pytest.raises(ClientError):
        await env.wallet_service.attach_wallet(wallet.id, env.ws3, auto_topup_category_id=exp2)
    with pytest.raises(NotFoundError):
        await env.wallet_service.attach_wallet(wallet.id, env.ws3, auto_topup_category_id=inc2)

    inc3 = await env.make_category(env.ws3, CategoryType.INCOME, "Доход 3")
    attached3 = await env.wallet_service.attach_wallet(wallet.id, env.ws3, auto_topup_category_id=inc3)
    assert attached3.workspace_count == 3
    assert attached3.auto_topup_category_id == inc3
    assert await env.wallet_service.list_available_wallets(env.ws3, limit=20, offset=0) == ([], 0)


async def test_shared_update_and_currency_protection_across_links() -> None:
    env = MultiWorkspaceEnv()
    await env.setup()
    inc1 = await env.make_category(env.ws1, CategoryType.INCOME)
    wallet = await env.wallet_service.create_wallet(
        env.ws1, name="Старое", icon="wallet", currency_id=env.cny.id, auto_topup_category_id=inc1
    )
    await env.wallet_service.attach_wallet(wallet.id, env.ws2)

    # Общее переименование из ws2 видно в ws1, локальные категории не меняются
    updated = await env.wallet_service.update_wallet(
        wallet.id, env.ws2, name="Общее", icon="credit-card", currency_id=env.cny.id
    )
    assert updated.name == "Общее"
    assert updated.workspace_count == 2
    assert updated.auto_topup_category_id is None
    in_ws1 = await env.wallet_service.get_wallet(wallet.id, env.ws1)
    assert in_ws1.name == "Общее"
    assert in_ws1.icon == "credit-card"
    assert in_ws1.auto_topup_category_id == inc1

    # Смена валюты из ws2 блокируется из-за автопополнения в ws1
    with pytest.raises(ConflictError):
        await env.wallet_service.update_wallet(wallet.id, env.ws2, name="Общее", icon="wallet", currency_id=env.usd.id)

    # Кошелёк без автопополнения, но с операцией в ws1 — смена валюты из ws2 даёт 409
    w2 = await env.wallet_service.create_wallet(env.ws1, name="W2", icon="wallet", currency_id=env.cny.id)
    await env.wallet_service.attach_wallet(w2.id, env.ws2)
    await env.add_topup(env.ws1, w2.id, inc1, "100", "10", datetime(2026, 12, 10, 12))
    with pytest.raises(ConflictError):
        await env.wallet_service.update_wallet(w2.id, env.ws2, name="W2", icon="wallet", currency_id=env.usd.id)

    # После отключения ws1 остаётся is_rate_only — смена валюты всё равно запрещена
    await env.wallet_service.delete_wallet(w2.id, env.ws1)
    with pytest.raises(ConflictError):
        await env.wallet_service.update_wallet(w2.id, env.ws2, name="W2", icon="wallet", currency_id=env.usd.id)

    # Кошелёк с единственной ручной фиксацией — смена валюты запрещена
    w3 = await env.wallet_service.create_wallet(env.ws1, name="W3", icon="wallet", currency_id=env.cny.id)
    await env.wallet_service.attach_wallet(w3.id, env.ws2)
    await env.fixed_rate_service.create(
        env.ws1, wallet_id=w3.id, target_currency_id=env.eur.id, rate=Decimal("7"), occurred_at=datetime(2026, 12, 10)
    )
    with pytest.raises(ConflictError):
        await env.wallet_service.update_wallet(w3.id, env.ws2, name="W3", icon="wallet", currency_id=env.usd.id)


async def test_detach_preserves_topups_and_fixed_rates_and_last_delete_requires_confirmation() -> None:
    env = MultiWorkspaceEnv()
    await env.setup()
    inc1 = await env.make_category(env.ws1, CategoryType.INCOME)
    exp1 = await env.make_category(env.ws1, CategoryType.EXPENSE)
    exp2 = await env.make_category(env.ws2, CategoryType.EXPENSE)

    wallet = await env.wallet_service.create_wallet(
        env.ws1, name="Alipay", icon="wallet", currency_id=env.cny.id, auto_topup_category_id=inc1
    )
    await env.wallet_service.attach_wallet(wallet.id, env.ws2)

    manual_topup = await env.add_topup(env.ws1, wallet.id, inc1, "100", "10", datetime(2026, 12, 10, 10))
    expense1 = await env.add_expense(env.ws1, wallet.id, exp1, env.cny.id, "5", datetime(2026, 12, 10, 12))
    auto_topup = await env.add_topup(
        env.ws1, wallet.id, inc1, "140", "10", datetime(2026, 12, 10, 12), linked_expense_id=expense1.id
    )
    fixed = await env.fixed_rate_service.create(
        env.ws1,
        wallet_id=wallet.id,
        target_currency_id=env.eur.id,
        rate=Decimal("8"),
        occurred_at=datetime(2026, 12, 10),
    )
    await env.add_expense(env.ws2, wallet.id, exp2, env.cny.id, "2", datetime(2026, 12, 10, 15))

    # Отключение непоследней связи ws1
    await env.wallet_service.delete_wallet(wallet.id, env.ws1)
    assert await env.wallets.get_by_id(wallet.id, env.ws1) is None
    assert await env.transactions.get_by_id(expense1.id, env.ws1) is None
    assert await env.transactions.get_by_id(manual_topup.id, env.ws1) is None
    assert await env.transactions.get_by_id(auto_topup.id, env.ws1) is None
    assert {manual_topup.id, auto_topup.id}.issubset(env.transactions.rate_only_ids())

    # В ws2 кошелёк остался, курс считается по обоим сохранённым пополнениям (10 и 14 -> 12), но дохода нет!
    ws2_wallet = await env.wallet_service.get_wallet(wallet.id, env.ws2)
    assert ws2_wallet.workspace_count == 1
    rate = await env.wallet_rate.get_wallet_rate(wallet.id, env.ws2)
    assert rate.rate == Decimal("12.0000000000")
    _, buckets, _ = await env.analytics.get_analytics(
        env.ws2,
        date_from=None,
        date_to=None,
        wallet_id=None,
        category_id=None,
        currency_id=None,
        type=None,
        display_currency_id=None,
        group_by="wallet",
    )
    assert buckets == [(wallet.id, Decimal("0.00"), Decimal("24.00"))]

    # Ручные фиксации сохранились и видны через ws2
    assert await env.fixed_rates.get_by_id(fixed.id, env.ws2) is not None

    # Последнее отключение без подтверждения -> 409 без изменений
    with pytest.raises(ConflictError, match=DELETE_CONFLICT_MESSAGE):
        await env.wallet_service.delete_wallet(wallet.id, env.ws2)
    assert await env.wallets.get_by_id(wallet.id, env.ws2) is not None

    # С подтверждением -> удаляется всё
    await env.wallet_service.delete_wallet(wallet.id, env.ws2, confirm_delete=True)
    assert await env.wallets.get_by_id(wallet.id, env.ws2) is None
    assert env.transactions.rate_only_ids() == set()
    assert not await env.fixed_rates.references_wallet(wallet.id)


async def test_delete_workspace_preserves_shared_and_deletes_solo_wallets() -> None:
    env = MultiWorkspaceEnv()
    await env.setup()
    inc1 = await env.make_category(env.ws1, CategoryType.INCOME)
    exp2 = await env.make_category(env.ws2, CategoryType.EXPENSE)

    shared = await env.wallet_service.create_wallet(env.ws1, name="Общий", icon="wallet", currency_id=env.cny.id)
    solo = await env.wallet_service.create_wallet(env.ws1, name="Одиночный", icon="wallet", currency_id=env.cny.id)
    await env.wallet_service.attach_wallet(shared.id, env.ws2)

    topup_shared = await env.add_topup(env.ws1, shared.id, inc1, "120", "10", datetime(2026, 12, 10, 10))
    await env.add_topup(env.ws1, solo.id, inc1, "100", "10", datetime(2026, 12, 10, 10))
    await env.fixed_rate_service.create(
        env.ws1,
        wallet_id=shared.id,
        target_currency_id=env.eur.id,
        rate=Decimal("7"),
        occurred_at=datetime(2026, 12, 10),
    )
    await env.fixed_rate_service.create(
        env.ws1,
        wallet_id=solo.id,
        target_currency_id=env.eur.id,
        rate=Decimal("7"),
        occurred_at=datetime(2026, 12, 10),
    )
    await env.add_expense(env.ws2, shared.id, exp2, env.cny.id, "1", datetime(2026, 12, 10, 15))

    await env.workspace_service.delete_workspace(env.ws1, env.owner_id)

    assert topup_shared.id in env.transactions.rate_only_ids()
    assert not await env.transactions.references_wallet(solo.id)
    assert not await env.fixed_rates.references_wallet(solo.id)
    assert await env.fixed_rates.references_wallet(shared.id)
    assert (await env.wallet_rate.get_wallet_rate(shared.id, env.ws2)).rate == Decimal("12.0000000000")


async def test_usage_window_intersection_baseline_and_operation_equivalents() -> None:
    env = MultiWorkspaceEnv()
    await env.setup()
    inc1 = await env.make_category(env.ws1, CategoryType.INCOME)
    exp2 = await env.make_category(env.ws2, CategoryType.EXPENSE)

    wallet = await env.wallet_service.create_wallet(env.ws1, name="Alipay", icon="wallet", currency_id=env.cny.id)
    rub_wallet = await env.wallet_service.create_wallet(env.ws2, name="RUB", icon="wallet", currency_id=env.rub.id)
    await env.wallet_service.attach_wallet(wallet.id, env.ws2)

    # Пополнения в ws1: 4 дек (8), 7 дек (10), 10 дек 00:00 (12), 10 дек 18:00 (20), 21 дек (30)
    await env.add_topup(env.ws1, wallet.id, inc1, "80", "10", datetime(2026, 12, 4, 12))
    await env.add_topup(env.ws1, wallet.id, inc1, "100", "10", datetime(2026, 12, 7, 12))
    await env.add_topup(env.ws1, wallet.id, inc1, "120", "10", datetime(2026, 12, 10, 0, 0))
    await env.add_topup(env.ws1, wallet.id, inc1, "200", "10", datetime(2026, 12, 10, 18, 0))
    await env.add_topup(env.ws1, wallet.id, inc1, "300", "10", datetime(2026, 12, 21, 12))

    # Ручной курс без расходов: доступен через fixed-rates, но график пуст
    fixed = await env.fixed_rate_service.create(
        env.ws1,
        wallet_id=wallet.id,
        target_currency_id=env.eur.id,
        rate=Decimal("2"),
        occurred_at=datetime(2026, 12, 12, 12),
    )
    assert await env.fixed_rates.get_by_id(fixed.id, env.ws2) is not None
    assert (await env.wallet_rate.get_wallet_rate(wallet.id, env.ws2)).rate is None
    empty_hist = await env.rate_history.get_history(env.ws2, base_currency_id=env.eur.id, date_from=None, date_to=None)
    assert empty_hist.points == ()

    # Расходы в ws2: 5 дек (в другом кошельке RUB) и 20 дек (в RUB) — период всего ws2 = [5 дек, 20 дек]
    await env.add_expense(env.ws2, rub_wallet.id, exp2, env.rub.id, "10", datetime(2026, 12, 5, 12))
    await env.add_expense(env.ws2, rub_wallet.id, exp2, env.rub.id, "10", datetime(2026, 12, 20, 12))
    # Расход в CNY кошельке 10 дек 12:00 (исключённый не меняет период)
    cny_exp = await env.add_expense(env.ws2, wallet.id, exp2, env.cny.id, "10", datetime(2026, 12, 10, 12))

    # Аналитика с пересечением [6 дек, 10 дек 15:00]: попадают 7 дек (10) и 10 дек 00:00 (12) -> среднее 11
    _, buckets, _ = await env.analytics.get_analytics(
        env.ws2,
        date_from=datetime(2026, 12, 6, 0, 0),
        date_to=datetime(2026, 12, 10, 15, 0),
        wallet_id=wallet.id,
        category_id=None,
        currency_id=None,
        type=CategoryType.EXPENSE,
        display_currency_id=None,
        group_by="wallet",
    )
    assert buckets == [(wallet.id, Decimal("0.00"), Decimal("110.00"))]

    # Эквивалент расхода 10 дек 12:00: использует 7 дек (10) и 10 дек 00:00 (12) -> 11; 4 дек и 10 дек 18:00 исключены
    resolved = await env.equivalents.resolve(env.ws2, env.rub, [cny_exp])
    assert resolved[0].workspace_amount == Decimal("110.00")

    # Пополнение 4 дек (до периода 5 дек) НЕ берётся как baseline для 6 дек
    await env.fixed_rate_service.create(
        env.ws1,
        wallet_id=wallet.id,
        target_currency_id=env.eur.id,
        rate=Decimal("2"),
        occurred_at=datetime(2026, 12, 6, 12),
    )
    before_valid_topup = await env.rate_history.get_history(
        env.ws2,
        base_currency_id=env.eur.id,
        date_from=datetime(2026, 12, 6, 0, 0),
        date_to=datetime(2026, 12, 6, 23, 59),
    )
    assert before_valid_topup.points == ()

    # Baseline графика: date_from=10 дек 01:00, fixed 10 дек 12:00 -> baseline 10 дек 00:00 (12) -> 12/2=6
    await env.fixed_rate_service.create(
        env.ws1,
        wallet_id=wallet.id,
        target_currency_id=env.eur.id,
        rate=Decimal("2"),
        occurred_at=datetime(2026, 12, 10, 12),
    )
    hist = await env.rate_history.get_history(
        env.ws2,
        base_currency_id=env.eur.id,
        date_from=datetime(2026, 12, 10, 1, 0),
        date_to=datetime(2026, 12, 10, 15, 0),
    )
    assert [(p.date.isoformat(), p.rate) for p in hist.points] == [("2026-12-10", Decimal("6.0000000000"))]

    # Пустое пересечение (после периода использования 20 дек): baseline не создаёт точек!
    await env.fixed_rate_service.create(
        env.ws1,
        wallet_id=wallet.id,
        target_currency_id=env.eur.id,
        rate=Decimal("2"),
        occurred_at=datetime(2026, 12, 25, 12),
    )
    after_hist = await env.rate_history.get_history(
        env.ws2,
        base_currency_id=env.eur.id,
        date_from=datetime(2026, 12, 22, 0, 0),
        date_to=datetime(2026, 12, 30, 23, 59),
    )
    assert after_hist.points == ()
    assert after_hist.wallet_points == {}
